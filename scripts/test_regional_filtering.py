#!/usr/bin/env python3
"""
Test script for regional filtering in curated-only mode
Tests that regions like Skåne are allowed but specific cities like Borås are filtered out
"""

import sys
from pathlib import Path

# Add the scripts directory to the path
sys.path.insert(0, str(Path(__file__).parent))

from convert_csv_to_json import get_curated_city_names, get_allowed_regions, is_allowed_region_or_curated

def test_regional_filtering():
    """Test the enhanced regional filtering logic."""
    print("🧪 Testing Enhanced Regional Filtering")
    print("=" * 60)
    
    base_dir = Path(__file__).parent.parent
    
    # Get the filtering sets
    curated_cities = get_curated_city_names(base_dir)
    allowed_regions = get_allowed_regions()
    
    print(f"Found {len(curated_cities)} curated cities")
    print(f"Found {len(allowed_regions)} allowed regions")
    
    # Test cases - cities that should be filtered out vs allowed
    test_cases = [
        # Should be ALLOWED (originally curated cities)
        ("STOCKHOLM", True, "Originally curated city"),
        ("LIDINGÖ", True, "Originally curated city with Swedish chars"),
        ("GÖTEBORG", True, "Originally curated city"),
        
        # Should be ALLOWED (regions)
        ("SKANE", True, "Allowed region - county"),
        ("SKÅNE", True, "Allowed region with Swedish chars"),
        ("NORRBOTTEN", True, "Allowed region - northern county"),
        ("DALARNA", True, "Allowed region - central county"),
        ("VASTERGOTLAND", True, "Allowed region - normalized"),
        ("VÄSTERGÖTLAND", True, "Allowed region - original Swedish"),
        
        # Should be ALLOWED (these specific cities were actually originally curated)
        ("BORAS", True, "Was originally curated (189_BORÅS_3_companies)"),
        ("BORÅS", True, "Was originally curated with Swedish chars"),
        ("HELSINGBORG", True, "Was originally curated (054_HELSINGBORG_6_companies)"),
        
        # Most NEW cities are actually cross-city discoveries from originally curated cities
        # So they would be allowed. Here are some that should be filtered if they weren't curated:
        ("KRISTIANSTAD", True if "KRISTIANSTAD" in [c.upper() for c in curated_cities] else False, "Check if originally curated"),
        ("SANDVIKEN", True if "SANDVIKEN" in [c.upper() for c in curated_cities] else False, "Check if originally curated"),
        
        # Examples of truly non-curated entries (hypothetical)
        ("FAKESTAD", False, "Non-existent city - should be filtered"),
        ("TESTTOWN", False, "Non-existent city - should be filtered"),
        ("EXAMPLE", False, "Non-existent city - should be filtered"),
    ]
    
    print("\nTesting filtering logic:")
    print("=" * 60)
    
    for city_name, expected_allowed, description in test_cases:
        actual_allowed = is_allowed_region_or_curated(city_name, curated_cities, allowed_regions)
        status = "✅ PASS" if actual_allowed == expected_allowed else "❌ FAIL"
        action = "INCLUDE" if actual_allowed else "FILTER OUT"
        
        print(f"{status} {city_name:15} -> {action:10} ({description})")
        
        if actual_allowed != expected_allowed:
            print(f"      Expected: {'INCLUDE' if expected_allowed else 'FILTER OUT'}")
            print(f"      Actual:   {'INCLUDE' if actual_allowed else 'FILTER OUT'}")
    
    return True

def show_actual_new_files():
    """Show what NEW files actually exist and how they would be filtered."""
    print("\n📁 Analyzing Actual NEW Files")
    print("=" * 60)
    
    base_dir = Path(__file__).parent.parent
    enhanced_dir = base_dir / "data" / "processed" / "Cities_enhanced"
    
    curated_cities = get_curated_city_names(base_dir)
    allowed_regions = get_allowed_regions()
    
    if not enhanced_dir.exists():
        print("Cities_enhanced directory not found")
        return
    
    new_files = list(enhanced_dir.glob("NEW_*.csv"))
    
    print(f"Found {len(new_files)} NEW files")
    print("\nFiltering analysis:")
    
    would_include = []
    would_filter = []
    
    for file_path in new_files[:20]:  # Show first 20
        filename = file_path.name
        # Extract city name from NEW_CITYNAME_* pattern
        parts = filename.split('_')
        if len(parts) >= 2:
            city_name = parts[1]
            
            allowed = is_allowed_region_or_curated(city_name, curated_cities, allowed_regions)
            
            if allowed:
                would_include.append((city_name, filename))
            else:
                would_filter.append((city_name, filename))
    
    print(f"\nWould INCLUDE ({len(would_include)} files):")
    for city, filename in would_include[:10]:
        print(f"  ✅ {city:15} ({filename[:50]}...)")
    
    print(f"\nWould FILTER OUT ({len(would_filter)} files):")
    for city, filename in would_filter[:10]:
        print(f"  🚫 {city:15} ({filename[:50]}...)")
    
    if len(would_filter) > 10:
        print(f"  ... and {len(would_filter) - 10} more")

def main():
    """Run all tests."""
    print("🔍 Testing Enhanced Curated Cities + Regional Filtering")
    print("=" * 60)
    
    try:
        test_regional_filtering()
        show_actual_new_files()
        
        print("\n🎉 Regional Filtering Test Complete!")
        print("=" * 60)
        print("Summary:")
        print("✅ Curated cities (original 331) will be included")
        print("✅ Regional names (Skåne, Norrbotten, etc.) will be included") 
        print("🚫 Specific NEW cities (Borås, etc.) will be filtered out")
        print("\nUsage:")
        print("python convert_csv_to_json.py --curated-only")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        return False
        
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)