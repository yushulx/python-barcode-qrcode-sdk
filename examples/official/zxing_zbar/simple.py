import argparse
import json
import pyzbar.pyzbar as zbar
from PIL import Image
import zxingcpp
from dynamsoft_barcode_reader_bundle import *
import time
import os
import data
import cv2
import numpy as np

from src.matching import matched_payloads


def zxing_decode(filename):
    start = time.time()
    img = cv2.imread(filename)
    zxing_results = zxingcpp.read_barcodes(img)
    elapsed_time = time.time() - start
    print('ZXing: Elapsed time: {}ms'.format(int(elapsed_time * 1000)))
    return zxing_results


def zbar_decode(filename):
    start = time.time()
    zbar_results = zbar.decode(Image.open(filename))
    elapsed_time = time.time() - start
    print('ZBar: Elapsed time: {}ms'.format(int(elapsed_time * 1000)))
    return zbar_results


def dbr_decode(cvr_instance, filename):
    start = time.time()
    dbr_results = cvr_instance.capture(
        filename, EnumPresetTemplate.PT_READ_BARCODES.value)
    elapsed_time = time.time() - start
    print('Dynamsoft Barcode Reader: Elapsed time: {}ms'.format(
        int(elapsed_time * 1000)))

    return dbr_results


def load_cases(directory):
    """Return (image path, expected texts) pairs from a corpus or a flat folder.

    A directory holding ``manifest.jsonl`` is the Dynamsoft synthetic barcode
    corpus: the manifest supplies every expected payload, so multi-symbol frames
    and background-only controls are scored correctly. A plain folder still uses
    the older convention where the file name holds the expected value.
    """
    manifest = os.path.join(directory, 'manifest.jsonl')
    if os.path.isfile(manifest):
        cases = []
        with open(manifest, encoding='utf-8') as handle:
            for line in handle:
                sample = json.loads(line)
                cases.append((os.path.join(directory, sample['relative_path']),
                              [item['text'] for item in sample['ground_truth']],
                              [item['format'] for item in sample['ground_truth']],
                              sample['sample_id']))
        return cases

    files = [f for f in os.listdir(directory) if f.endswith('.jpg') or f.endswith('.png')]
    return [(os.path.join(directory, f), [f.split('_')[0]], None, f) for f in files]


def dataset(directory=None, cvr_instance=None):
    if directory != None:
        print(directory)
        cases = load_cases(directory)
        total_count = len(cases)
        if total_count == 0:
            print('No image files')
            return

        # Create a .xlsx file
        datafile = 'benchmark.xlsx'
        wb = data.get_workbook(datafile)
        index = 2

        print('Total count of barcode image files: {}'.format(total_count))
        zbar_count = 0
        dbr_count = 0
        zxing_count = 0

        for file_path, expected_texts, expected_formats, case_id in cases:
            expected_result = ' | '.join(text.strip() for text in expected_texts)
            print('{}: {}'.format(case_id, expected_result))

            def verdict(detected):
                matched = matched_payloads(expected_texts, expected_formats, detected)
                status = 'OK' if matched == len(expected_texts) else 'MISS'
                return '{} {}/{}'.format(status, matched, len(expected_texts))

            # ZBar
            zbar_detected = [{'data': result.data.decode("utf-8"), 'type': result.type}
                             for result in zbar_decode(file_path)]
            r1 = verdict(zbar_detected)
            if r1.startswith('OK'):
                zbar_count += 1

            # DBR
            r2 = 'no license'
            if cvr_instance != None:
                items = dbr_decode(cvr_instance, file_path).get_items()
                r2 = verdict([{'data': item.get_text(), 'type': item.get_format_string()}
                              for item in items])
                if r2.startswith('OK'):
                    dbr_count += 1

            # ZXing
            zxing_results = zxing_decode(file_path)
            r3 = verdict([{'data': result.text, 'type': result.format.name}
                          for result in zxing_results])
            if r3.startswith('OK'):
                zxing_count += 1

            # Add results to .xlsx file
            data.update_row(wb, index, case_id, expected_result, r1, r2, r3)
            index += 1

        zbar_rate = zbar_count * 100 / total_count
        print('ZBar recognition rate: {0:.2f}%'.format(zbar_rate))
        r1 = '{0:.2f}%'.format(zbar_rate)

        r2 = ''
        if cvr_instance != None:
            dbr_rate = dbr_count * 100 / total_count
            print('DBR recognition rate: {0:.2f}%'.format(dbr_rate))
            r2 = '{0:.2f}%'.format(dbr_rate)

        zxing_rate = zxing_count * 100 / total_count
        print('ZXing recognition rate: {0:.2f}%'.format(zxing_rate))
        r3 = '{0:.2f}%'.format(zxing_rate)

        data.set_recognition_rate(wb, index, r1, r2, r3)
        # Save data to .xlsx file
        data.save_workbook(wb, datafile)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-i", "--image", type=str,
                    help="path to input image")
    ap.add_argument("-d", "--dataset", type=str, default="existing_dataset",
                    help="synthetic-benchmark/dataset-by-format, or a folder of images")
    args = vars(ap.parse_args())

    image = args["image"]
    directory = args["dataset"]
    if image == None and directory == None:
        print('''
        Usage:
            python app.py -i <image_file>
            python simple.py -d <dataset_folder>
        ''')
        return

    # Initialize Dynamsoft Barcode Reader (barcode module of Dynamsoft Capture Vision)
    error_code, error_message = LicenseManager.init_license(
        "DLS2eyJoYW5kc2hha2VDb2RlIjoiMjAwMDAxLTE2NDk4Mjk3OTI2MzUiLCJvcmdhbml6YXRpb25JRCI6IjIwMDAwMSIsInNlc3Npb25QYXNzd29yZCI6IndTcGR6Vm05WDJrcEQ5YUoifQ==")

    if error_code != EnumErrorCode.EC_OK and error_code != EnumErrorCode.EC_LICENSE_CACHE_USED:
        print("License initialization failed: ErrorCode:",
              error_code, ", ErrorString:", error_message)
    cvr_instance = CaptureVisionRouter()

    # Widen the preset to BF_ALL so the quick report reads the same formats as
    # run_benchmark.py.
    template = EnumPresetTemplate.PT_READ_BARCODES.value
    code, message, settings = cvr_instance.get_simplified_settings(template)
    if settings is not None:
        settings.barcode_settings.barcode_format_ids = EnumBarcodeFormat.BF_ALL
        settings.barcode_settings.expected_barcodes_count = 0
        cvr_instance.update_settings(template, settings)

    if image != None:
        img = cv2.imread(image)
        copy = img.copy()
        # ZXing
        zxing_results = zxing_decode(image)
        if zxing_results != None:
            for result in zxing_results:
                print('ZXing Text: {}, format: {}'.format(
                    result.text, result.format))

                cv2.drawContours(
                    img, [np.intp([(result.position.top_left.x, result.position.top_left.y), (result.position.top_right.x, result.position.top_right.y), (result.position.bottom_right.x, result.position.bottom_right.y), (result.position.bottom_left.x, result.position.bottom_left.y)
                                   ])], 0, (0, 255, 0), 2)

            cv2.imshow('ZXing', img)

        # ZBar
        img = copy.copy()
        zbar_results = zbar_decode(image)

        if len(zbar_results) > 0:
            for zbar_result in zbar_results:
                print('ZBar Text: {}, format: {}'.format(
                    zbar_result.data.decode("utf-8"), zbar_result.type))

                cv2.drawContours(
                    img, [np.intp([zbar_result.polygon[0], zbar_result.polygon[1], zbar_result.polygon[2], zbar_result.polygon[3]
                                   ])], 0, (0, 255, 0), 2)

            cv2.imshow('zbar', img)

        # Dynamsoft Barcode Reader
        img = copy.copy()
        dbr_results = dbr_decode(cvr_instance, image)
        items = dbr_results.get_items()

        if len(items) > 0:
            for item in items:
                print('Dynamsoft Barcode Reader Text: {}, format: {}'.format(
                    item.get_text(), item.get_format_string()))
                location = item.get_location()

                x1 = location.points[0].x
                y1 = location.points[0].y
                x2 = location.points[1].x
                y2 = location.points[1].y
                x3 = location.points[2].x
                y3 = location.points[2].y
                x4 = location.points[3].x
                y4 = location.points[3].y
                cv2.drawContours(
                    img, [np.intp([(x1, y1), (x2, y2), (x3, y3), (x4, y4)])], 0, (0, 255, 0), 2)

        cv2.imshow('Dynamsoft Barcode Reader', img)

        cv2.waitKey(0)

    elif directory != None:
        dataset(directory, cvr_instance=cvr_instance)


if __name__ == "__main__":
    main()
