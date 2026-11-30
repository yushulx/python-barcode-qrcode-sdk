#!/usr/bin/env python3
"""
Barcode Reader Benchmark Runner
Scores ZXing-C++, PyZBar and Dynamsoft Barcode Reader on the Dynamsoft
synthetic barcode corpus (8,000 images, 11,372 annotated symbols).
"""

import sys
import json
import argparse
from pathlib import Path

# Add src directory to Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.benchmark_framework import BenchmarkFramework
from src.barcode_readers import create_reader
from src.synthetic_dataset import default_dataset, load_test_cases, summarize
from src.performance_analysis import PerformanceAnalyzer, ReportGenerator


def step1_load_test_cases(dataset_dir: str, limit: int = 0, scenarios=None) -> list:
    """Step 1: Load the verified synthetic corpus manifest."""
    print("\n" + "="*60)
    print("STEP 1: LOADING SYNTHETIC CORPUS")
    print("="*60)
    print(f"\n📁 Dataset: {dataset_dir}")

    test_cases = load_test_cases(Path(dataset_dir), limit=limit, scenarios=scenarios)
    corpus = summarize(test_cases)

    print(f"\n✅ Loaded {corpus['images']:,} images with {corpus['symbols']:,} annotated symbols")
    for bucket in ("single", "multiple", "angled", "challenging", "control"):
        if corpus.get(bucket):
            print(f"   {bucket:12s} {corpus[bucket]:,} images")
    return test_cases


def step2_run_benchmark(config_path: str, test_cases: list) -> list:
    """Step 2: Run benchmark with all enabled SDKs."""
    print("\n" + "="*60)
    print("STEP 2: RUNNING BENCHMARK")
    print("="*60)

    with open(config_path, 'r') as f:
        config = json.load(f)

    framework = BenchmarkFramework(config_path)

    print("\n🔧 Setting up barcode readers...")
    libraries_config = config.get('libraries', {})
    reader_count = 0

    for library_name, lib_config in libraries_config.items():
        if lib_config.get('enabled', False):
            try:
                reader = create_reader(library_name, lib_config)
                framework.add_reader(reader)
                print(f"   ✅ {library_name}")
                reader_count += 1
            except Exception as e:
                print(f"   ❌ {library_name}: {e}")

    if reader_count == 0:
        print("\n❌ No enabled readers found in configuration!")
        return None

    print(f"\n📋 Adding {len(test_cases):,} test cases...")
    for test_case in test_cases:
        framework.add_test_case(test_case)

    print("\n🏃 Running benchmark tests...")
    print("This may take a while on the full corpus...")
    results = framework.run_all_tests()

    print("\n💾 Saving results...")
    output_dir = "results"
    framework.save_results(output_dir)

    print("\n✅ Benchmark completed!")
    print(f"   Total tests run: {len(results)}")
    print(f"   Results saved to: {output_dir}/")
    return results


def step3_analyze_results(results):
    """Step 3: Analyze results and generate reports."""
    print("\n" + "="*60)
    print("STEP 3: ANALYZING RESULTS & GENERATING REPORTS")
    print("="*60)
    
    if results is None or len(results) == 0:
        print("\n❌ No results to analyze!")
        return
    
    # Initialize analyzer
    analyzer = PerformanceAnalyzer(results)
    
    # Calculate statistics
    print("\n📊 Calculating statistics...")
    summary = analyzer.calculate_summary_statistics()
    angled_perf = analyzer.analyze_angled_barcode_performance()
    multiple_perf = analyzer.analyze_multiple_barcode_performance()
    existing_perf = analyzer.analyze_existing_dataset_performance()
    
    # Generate charts
    print("📈 Generating performance charts...")
    try:
        analyzer.generate_performance_charts("results/charts")
        print("   ✅ Charts saved to: results/charts/")
    except Exception as e:
        print(f"   ⚠️  Chart generation failed: {e}")
    
    # Generate HTML report
    print("📄 Generating HTML report...")
    try:
        report_gen = ReportGenerator(analyzer)
        report_path = report_gen.generate_html_report("results/benchmark_report.html")
        print(f"   ✅ Report saved to: {report_path}")
    except Exception as e:
        print(f"   ⚠️  Report generation failed: {e}")
    
    # Display summary
    print("\n" + "="*60)
    print("BENCHMARK SUMMARY")
    print("="*60)
    
    print(f"\n📊 Overall Statistics:")
    print(f"   Total tests: {summary.get('total_tests', 0)}")
    print(f"   Successful: {summary.get('successful_tests', 0)}")
    print(f"   Failed: {summary.get('failed_tests', 0)}")
    print(f"   Success rate: {summary.get('overall_success_rate', 0)*100:.1f}%")
    
    print(f"\n🔬 Libraries tested:")
    for lib in summary.get('libraries_tested', []):
        print(f"   - {lib}")
    
    # Library performance details
    print(f"\n📈 Performance by Library:")
    lib_stats = summary.get('library_statistics', {})
    for lib_name, stats in lib_stats.items():
        print(f"\n   {lib_name}:")
        print(f"      Success rate: {stats.get('success_rate', 0)*100:.1f}%")
        print(f"      Avg detection time: {stats.get('avg_detection_time_ms', 0):.2f} ms")
    
    # Key focus areas
    if angled_perf.get('best_performing_library'):
        print(f"\n🏆 Best Angled Barcode Performance:")
        print(f"   {angled_perf['best_performing_library']}")
        best_lib = angled_perf['best_performing_library']
        perf = angled_perf['libraries_performance'][best_lib]
        print(f"   Success rate: {perf.get('success_rate', 0)*100:.1f}%")
        print(f"   Avg detection time: {perf.get('avg_detection_time_ms', 0):.2f} ms")
    
    if multiple_perf.get('best_performing_library'):
        print(f"\n🏆 Best Multiple Barcode Performance:")
        print(f"   {multiple_perf['best_performing_library']}")
        best_lib = multiple_perf['best_performing_library']
        perf = multiple_perf['libraries_performance'][best_lib]
        print(f"   Success rate: {perf.get('success_rate', 0)*100:.1f}%")
        print(f"   Avg barcodes detected: {perf.get('avg_barcodes_detected', 0):.1f}")
    
    if existing_perf.get('best_performing_library'):
        print(f"\n🏆 Best Existing Dataset Performance (Real-world Images):")
        print(f"   {existing_perf['best_performing_library']}")
        best_lib = existing_perf['best_performing_library']
        perf = existing_perf['libraries_performance'][best_lib]
        print(f"   Success rate: {perf.get('success_rate', 0)*100:.1f}%")
        print(f"   Avg detection time: {perf.get('avg_detection_time_ms', 0):.2f} ms")
        print(f"   Total tested: {existing_perf.get('total_existing_tests', 0)} images")
    
    print("\n✅ Analysis complete!")


def main():
    """Main execution function."""
    parser = argparse.ArgumentParser(description="Barcode SDK benchmark on the synthetic corpus")
    parser.add_argument("--config", default="config/benchmark_config.json")
    parser.add_argument("--dataset", default=None,
                        help="Path to synthetic-benchmark/dataset-by-format")
    parser.add_argument("--scenario", nargs="+", default=None,
                        help="Only run these manifest scenarios, e.g. clean rotation")
    parser.add_argument("--limit", type=int, default=0,
                        help="Smoke-test prefix size; 0 runs the whole corpus")
    args = parser.parse_args()

    print("\n" + "="*60)
    print("BARCODE SDK BENCHMARK")
    print("Comparing: ZXing-C++, PyZBar, Dynamsoft Barcode Reader")
    print("="*60)

    with open(args.config, 'r') as f:
        config = json.load(f)
    dataset_dir = args.dataset or config.get("output", {}).get("dataset_directory") or str(default_dataset())

    try:
        test_cases = step1_load_test_cases(dataset_dir, args.limit, args.scenario)
        if not test_cases:
            print("\n❌ No test cases loaded.")
            return

        print("\n" + "-"*60)
        results = step2_run_benchmark(args.config, test_cases)

        if results is None:
            print("\n❌ Benchmark failed. Please check the errors above.")
            return

        print("\n" + "-"*60)
        step3_analyze_results(results)

        print("\n" + "="*60)
        print("🎉 BENCHMARK COMPLETED SUCCESSFULLY!")
        print("="*60)
        print("\n📁 Results are available in:")
        print("   - results/detailed_results.json  (raw data)")
        print("   - results/summary_results.csv    (summary table)")
        print("   - results/benchmark_report.html  (full report)")
        print("   - results/charts/                (performance charts)")

    except KeyboardInterrupt:
        print("\n\n⏹️  Benchmark interrupted by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
