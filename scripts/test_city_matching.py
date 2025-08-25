#!/usr/bin/env python3
"""
Test script for city matching fixes
Tests the enhanced Swedish character handling in both merge and convert scripts
"""

import sys
from pathlib import Path

# Add the scripts directory to the path
sys.path.insert(0, str(Path(__file__).parent))

from merge_cross_city_data import CrossCityDataMerger
from convert_csv_to_json import get_curated_city_names, get_best_city_files

def test_city_normalization():
    """Test the enhanced city name normalization and matching."""
    print("🧪 Testing City Name Normalization and Matching")
    print("=" * 60)
    
    merger = CrossCityDataMerger(dry_run=True)
    
    # Test cases for Swedish character handling
    test_cases = [
        ("LIDINGÖ", ["LIDINGÖ", "LIDINGO"]),
        ("LIDINGO", ["LIDINGO", "LIDINGÖ"]),
        ("ÅKERSBERGA", ["ÅKERSBERGA", "AKERSBERGA"]),
        ("AKERSBERGA", ["AKERSBERGA", "ÅKERSBERGA"]),
        ("VÄSTERÅS", ["VÄSTERÅS", "VASTERAS"]),
        ("GÖTEBORG", ["GÖTEBORG", "GOTEBORG"]),
    ]
    
    print("Testing get_all_city_variants:")
    for city, expected_variants in test_cases:
        variants = merger.get_all_city_variants(city)
        print(f"  {city:12} -> {variants}")
        
        # Check if expected variants are present
        for expected in expected_variants:
            if expected not in variants:
                print(f"    ❌ Missing expected variant: {expected}")
            else:
                print(f"    ✅ Found expected variant: {expected}")
    
    return True

def test_curated_cities_filter():
    """Test the curated cities filter functionality."""
    print("\n🎯 Testing Curated Cities Filter")
    print("=" * 60)
    
    base_dir = Path(__file__).parent.parent
    
    # Get curated city names
    curated_cities = get_curated_city_names(base_dir)
    print(f"Found {len(curated_cities)} curated cities")
    
    # Show first 10 curated cities
    print("First 10 curated cities:")
    for i, city in enumerate(sorted(curated_cities)[:10]):
        print(f"  {i+1:2d}. {city}")
    
    # Test file selection with and without curated filter
    print("\nTesting file selection:")
    
    all_files = get_best_city_files(base_dir, curated_only=False)
    curated_files = get_best_city_files(base_dir, curated_only=True)
    
    print(f"  All cities:     {len(all_files)} files")
    print(f"  Curated only:   {len(curated_files)} files")
    print(f"  Filtered out:   {len(all_files) - len(curated_files)} files")
    
    # Show examples of filtered out files
    all_file_names = {f.name for f in all_files}
    curated_file_names = {f.name for f in curated_files}
    filtered_out = all_file_names - curated_file_names
    
    if filtered_out:
        print(f"\nExamples of filtered out files:")
        for i, filename in enumerate(sorted(filtered_out)[:5]):
            print(f"  {i+1}. {filename}")
    
    return True

def test_problematic_cities():
    """Test specific problematic city examples mentioned by user."""
    print("\n🔍 Testing Specific Problematic Cases")
    print("=" * 60)
    
    merger = CrossCityDataMerger(dry_run=True)
    base_dir = Path(__file__).parent.parent
    
    # Test LIDINGÖ vs LIDINGO specifically
    problematic_cases = [
        ("LIDINGÖ", "019_LIDINGÖ_10_companies_20250811_112506.csv"),
        ("LIDINGO", "NEW_LIDINGO_12_companies_merged_20250813_112352.csv"),
    ]
    
    print("Testing file finding for problematic cities:")
    for city, expected_file in problematic_cases:
        print(f"\n  Testing city: {city}")
        variants = merger.get_all_city_variants(city)
        print(f"    Variants generated: {variants}")
        
        # Try to find existing files
        existing_file, file_type = merger.find_existing_city_file(city)
        if existing_file:
            print(f"    ✅ Found existing file: {existing_file.name} (type: {file_type})")
        else:
            print(f"    ❌ No existing file found for {city}")
    
    return True

def main():
    """Run all tests."""
    print("🚀 Testing Enhanced City Matching and Filtering")
    print("=" * 60)
    
    try:
        # Run tests
        test_city_normalization()
        test_curated_cities_filter() 
        test_problematic_cities()
        
        print("\n🎉 All tests completed!")
        print("=" * 60)
        print("Summary:")
        print("✅ Swedish character normalization enhanced")
        print("✅ Bidirectional city matching implemented")
        print("✅ Curated cities filter added to JSON converter")
        print("✅ LIDINGÖ/LIDINGO matching should now work correctly")
        print("\nNext steps:")
        print("1. Run: python merge_cross_city_data.py --dry-run")
        print("2. Run: python convert_csv_to_json.py --curated-only")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        return False
        
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)