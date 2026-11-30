#!/usr/bin/env python3
"""
Barcode Reader Benchmark Runner
Main script to run comprehensive barcode reader benchmarks.
"""

import sys
import os
import json
import argparse
from pathlib import Path
import traceback

# Add src directory to Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.benchmark_framework import BenchmarkFramework, TestCase
from src.barcode_readers import create_reader
from src.synthetic_dataset import default_dataset, load_test_cases, summarize
from src.performance_analysis import PerformanceAnalyzer, ReportGenerator


def load_test_cases_from_dataset(dataset_dir: str, limit: int = 0, scenarios=None) -> list:
    """Load test cases from the synthetic corpus manifest."""
    try:
        return load_test_cases(Path(dataset_dir), limit=limit, scenarios=scenarios)
    except FileNotFoundError as error:
        print(f"❌ {error}")
        return []


def setup_readers_from_config(config: dict) -> list:
    """Set up barcode readers based on configuration."""
    readers = []
    libraries_config = config.get('libraries', {})
    
    for library_name, lib_config in libraries_config.items():
        if not lib_config.get('enabled', False):
            print(f"Skipping disabled library: {library_name}")
            continue
        
        try:
            reader = create_reader(library_name, lib_config)
            readers.append(reader)
            print(f"✅ Added reader: {library_name}")
        except Exception as e:
            print(f"❌ Failed to create reader {library_name}: {e}")
    
    return readers


def main():
    """Main benchmark execution function."""
    parser = argparse.ArgumentParser(description="Barcode Reader Benchmark Tool")
    parser.add_argument("--config", default="config/benchmark_config.json", 
                       help="Path to benchmark configuration file")
    parser.add_argument("--dataset", default=None,
                       help="Path to synthetic-benchmark/dataset-by-format (default: config value)")
    parser.add_argument("--scenario", nargs="+", default=None,
                       help="Only run these manifest scenarios, e.g. clean rotation")
    parser.add_argument("--limit", type=int, default=0,
                       help="Smoke-test prefix size; 0 runs the whole corpus")
    parser.add_argument("--libraries", nargs="+", 
                       help="Specific libraries to test (overrides config)")
    parser.add_argument("--output-dir", default="results",
                       help="Output directory for results")
    parser.add_argument("--no-charts", action="store_true",
                       help="Skip generating performance charts")
    parser.add_argument("--verbose", action="store_true",
                       help="Enable verbose output")
    
    args = parser.parse_args()
    
    # Load configuration
    try:
        with open(args.config, 'r') as f:
            config = json.load(f)
    except FileNotFoundError:
        print(f"❌ Configuration file not found: {args.config}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON in configuration file: {e}")
        sys.exit(1)
    
    print("🚀 Starting Barcode Reader Benchmark")
    print("="*50)
    
    # Step 1: Load the synthetic corpus manifest
    dataset_dir = args.dataset or config.get("output", {}).get("dataset_directory") or str(default_dataset())
    print(f"📋 Loading test cases from {dataset_dir}")
    test_cases = load_test_cases_from_dataset(dataset_dir, args.limit, args.scenario)

    if not test_cases:
        print("❌ No test cases loaded. Point --dataset at synthetic-benchmark/dataset-by-format.")
        sys.exit(1)

    corpus = summarize(test_cases)
    print(f"✅ Loaded {corpus['images']:,} images with {corpus['symbols']:,} annotated symbols")
    for bucket in ("single", "multiple", "angled", "challenging", "control"):
        if corpus.get(bucket):
            print(f"   {bucket:12s} {corpus[bucket]:,} images")
    print()
    
    # Step 3: Set up readers
    print("🔧 Setting up barcode readers...")
    readers = setup_readers_from_config(config)
    
    if not readers:
        print("❌ No valid readers configured. Please check your configuration.")
        sys.exit(1)
    
    print(f"✅ Set up {len(readers)} readers")
    print()
    
    # Step 4: Initialize benchmark framework
    print("🎯 Initializing benchmark framework...")
    framework = BenchmarkFramework(args.config)
    
    # Add readers
    for reader in readers:
        framework.add_reader(reader)
    
    # Add test cases
    for test_case in test_cases:
        framework.add_test_case(test_case)
    
    print("✅ Benchmark framework initialized")
    print()
    
    # Step 5: Run benchmark
    print("🏃 Running benchmark tests...")
    print("This may take several minutes depending on the number of tests...")
    
    try:
        results = framework.run_all_tests()
        print(f"✅ Completed {len(results)} benchmark tests")
        print()
        
        # Step 6: Analyze results
        print("📊 Analyzing results...")
        analyzer = PerformanceAnalyzer(results)
        
        # Calculate statistics
        summary_stats = analyzer.calculate_summary_statistics()
        challenging_performance = analyzer.analyze_challenging_barcode_performance()
        angled_performance = analyzer.analyze_angled_barcode_performance()
        multiple_performance = analyzer.analyze_multiple_barcode_performance()
        
        print("✅ Results analysis completed")
        print()
        
        # Step 7: Generate reports
        print("📝 Generating reports...")
        
        # Create output directory
        output_dir = Path(args.output_dir)
        output_dir.mkdir(exist_ok=True)
        
        # Save raw results
        framework.save_results(str(output_dir))
        
        # Generate charts if requested
        if not args.no_charts:
            print("📈 Generating performance charts...")
            analyzer.generate_performance_charts(str(output_dir / "charts"))
            print("✅ Charts generated")
        
        # Generate HTML report
        print("📄 Generating HTML report...")
        report_generator = ReportGenerator(analyzer)
        report_path = report_generator.generate_html_report(str(output_dir / "benchmark_report.html"))
        
        print(f"✅ HTML report generated: {report_path}")
        print()
        
        # Step 8: Display summary
        print("📋 Benchmark Summary")
        print("="*30)
        
        print(f"Total tests run: {summary_stats.get('total_tests', 0)}")
        print(f"Overall success rate: {summary_stats.get('overall_success_rate', 0)*100:.1f}%")
        print(f"Libraries tested: {', '.join(summary_stats.get('libraries_tested', []))}")
        
        if angled_performance.get('best_performing_library'):
            print(f"🏆 Best angled barcode performance: {angled_performance['best_performing_library']}")
        
        if multiple_performance.get('best_performing_library'):
            print(f"🏆 Best multiple barcode performance: {multiple_performance['best_performing_library']}")

        if challenging_performance.get('best_performing_library'):
            print(f"🏆 Best challenging conditions performance: {challenging_performance['best_performing_library']}")
        
        print()
        print(f"📁 All results saved to: {output_dir.absolute()}")
        print(f"📊 Main report: {report_path}")
        
        # Step 9: Show the best reader per focus area
        print()
        print("🎯 Best success rate by focus area:")
        print("-" * 40)

        for label, performance in (("angled", angled_performance),
                                   ("multiple", multiple_performance),
                                   ("challenging", challenging_performance)):
            if performance.get('best_performing_library'):
                best = performance['best_performing_library']
                rate = performance['libraries_performance'][best]['success_rate']
                print(f"• {label:12s} {best} ({rate*100:.1f}% success rate)")

        
    except KeyboardInterrupt:
        print("\n⏹️  Benchmark interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error during benchmark execution: {e}")
        if args.verbose:
            traceback.print_exc()
        sys.exit(1)
    finally:
        # Cleanup
        try:
            framework.cleanup()
        except:
            pass
    
    print("\n🎉 Benchmark completed successfully!")
    print("   Open results/benchmark_report.html for the per-scenario tables,")
    print("   and results/detailed_results.json for every decode record.")


if __name__ == "__main__":
    main()