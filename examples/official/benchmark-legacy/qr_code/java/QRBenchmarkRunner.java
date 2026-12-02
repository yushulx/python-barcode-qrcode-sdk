/*
 * Java backend for the QR Code benchmark re-run (BoofCV only).
 *
 * BoofCV has no official Python API -- pyboof is a JVM bridge, so the native
 * Java interface is both the reference implementation and the fastest path.
 * Every other engine in this benchmark runs in Python (see ../engines.py).
 *
 * Decodes every image listed in <output>/image_list.txt with BoofCV 1.6.0 and
 * writes one JSON file per image in the archived benchmark's shape:
 *
 *   {"results": [{"barcodeFormat": ..., "barcodeText": ..., "barcodeBytes": ...,
 *                  "x1": ..., "y1": ..., ... "x4": ..., "y4": ...}],
 *    "elapsedTime": milliseconds}
 *
 * Only detector.process() is timed. File I/O and image conversion happen
 * outside the timer, matching the Python engines in ../benchmark_all.py.
 *
 * Usage:
 *   java -cp "lib/*;classes" QRBenchmarkRunner \
 *        --dataset <root> --output <dir>
 */
import boofcv.abst.fiducial.QrCodePreciseDetector;
import boofcv.alg.fiducial.qrcode.QrCode;
import boofcv.factory.fiducial.ConfigQrCode;
import boofcv.factory.fiducial.FactoryFiducial;
import boofcv.io.image.ConvertBufferedImage;
import boofcv.io.image.UtilImageIO;
import boofcv.struct.image.GrayU8;
import georegression.struct.point.Point2D_F64;
import georegression.struct.shapes.Polygon2D_F64;

import java.awt.image.BufferedImage;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

public final class QRBenchmarkRunner {

    private static final String DISPLAY_NAME = "BoofCV";

    public static void main(String[] args) throws Exception {
        Path dataset = null;
        Path output = null;
        int limit = 0;
        String config = "precision";
        for (int i = 0; i < args.length; i++) {
            switch (args[i]) {
                case "--dataset": dataset = Paths.get(args[++i]); break;
                case "--output": output = Paths.get(args[++i]); break;
                case "--limit": limit = Integer.parseInt(args[++i]); break;
                case "--config": config = args[++i]; break;
                default: throw new IllegalArgumentException("unknown option: " + args[i]);
            }
        }
        if (dataset == null || output == null) {
            throw new IllegalArgumentException("--dataset and --output are required");
        }

        List<String> images = Files.readAllLines(output.resolve("image_list.txt"), StandardCharsets.UTF_8);
        if (limit > 0 && limit < images.size()) {
            images = images.subList(0, limit);
        }
        Path detDir = output.resolve("detection_results");
        Files.createDirectories(detDir);

        // One detector for the whole run, like the Python engines. `precision`
        // is BoofCV's default local-Otsu configuration; `fast` trades accuracy
        // for a global threshold and is kept for A/B checks only.
        ConfigQrCode qrConfig = config.equals("fast")
                ? ConfigQrCode.fast() : new ConfigQrCode();
        QrCodePreciseDetector<GrayU8> detector =
                FactoryFiducial.qrcode(qrConfig, GrayU8.class);

        int done = 0;
        for (String name : images) {
            name = name.trim();
            if (name.isEmpty()) continue;
            File imageFile = dataset.resolve("images").resolve(name).toFile();
            String stem = name.contains(".")
                    ? name.substring(0, name.lastIndexOf('.')) : name;
            String json;
            try {
                BufferedImage buffered = UtilImageIO.loadImage(imageFile.getAbsolutePath());
                if (buffered == null) throw new IllegalStateException("unreadable image");
                json = decode(detector, buffered);
            } catch (Exception ex) {
                json = "{\"results\": [], \"elapsedTime\": 0, \"error\": "
                        + quote(ex.getClass().getSimpleName() + ": " + ex.getMessage()) + "}";
                System.err.println("  [warn] " + name + ": " + ex);
            }
            Path dest = detDir.resolve(stem + "-" + DISPLAY_NAME + ".json");
            Files.createDirectories(dest.getParent());
            Files.write(dest, json.getBytes(StandardCharsets.UTF_8));
            done++;
            if (done % 100 == 0 || done == images.size()) {
                System.out.println("  " + DISPLAY_NAME + " " + done + "/" + images.size());
            }
        }
        System.out.println("  " + DISPLAY_NAME + " wrote " + done + " files");
    }

    /** BoofCV exposes a real four-corner bounding polygon for each QR code. */
    private static String decode(QrCodePreciseDetector<GrayU8> detector, BufferedImage image) {
        GrayU8 gray = ConvertBufferedImage.convertFromSingle(image, null, GrayU8.class);
        long begin = System.nanoTime();
        detector.process(gray);
        List<QrCode> detections = new ArrayList<>(detector.getDetections());
        double elapsedMs = (System.nanoTime() - begin) / 1_000_000.0;

        StringBuilder rows = new StringBuilder();
        for (QrCode qr : detections) {
            if (rows.length() > 0) rows.append(", ");
            double[] quad = new double[8];
            Polygon2D_F64 bounds = qr.bounds;
            for (int i = 0; i < 4; i++) {
                Point2D_F64 p = bounds.get(i);
                quad[2 * i] = p.x;
                quad[2 * i + 1] = p.y;
            }
            rows.append(resultJSON(qr.message, quad));
        }
        return "{\"results\": [" + rows + "], \"elapsedTime\": "
                + String.format(Locale.ROOT, "%.2f", elapsedMs) + "}";
    }

    private static String resultJSON(String text, double[] quad) {
        String value = text == null ? "" : text;
        StringBuilder sb = new StringBuilder("{");
        sb.append("\"barcodeFormat\": \"QR_CODE\", ");
        sb.append("\"barcodeText\": ").append(quote(value)).append(", ");
        sb.append("\"barcodeBytes\": ")
          .append(quote(bytesToHex(value.getBytes(StandardCharsets.UTF_16BE)))).append(", ");
        for (int i = 0; i < 4; i++) {
            sb.append("\"x").append(i + 1).append("\": ")
              .append(String.format(Locale.ROOT, "%.2f", quad[2 * i])).append(", ");
            sb.append("\"y").append(i + 1).append("\": ")
              .append(String.format(Locale.ROOT, "%.2f", quad[2 * i + 1])).append(", ");
        }
        sb.setLength(sb.length() - 2);
        return sb.append("}").toString();
    }

    private static String bytesToHex(byte[] raw) {
        if (raw == null || raw.length == 0) return "";
        StringBuilder sb = new StringBuilder(raw.length * 2);
        for (byte b : raw) sb.append(String.format("%02x", b & 0xff));
        return sb.toString();
    }

    private static String quote(String value) {
        StringBuilder sb = new StringBuilder("\"");
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            switch (c) {
                case '"': sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) sb.append(String.format(Locale.ROOT, "\\u%04x", (int) c));
                    else sb.append(c);
            }
        }
        return sb.append("\"").toString();
    }
}
