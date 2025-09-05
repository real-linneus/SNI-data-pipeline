#!/usr/bin/env python3
"""
CSV to JSON Converter for Directory Website
Converts AI-summarized company CSV files to JSON format for Next.js website
"""

import pandas as pd
import json
import os
import logging
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Set
import re
import urllib.parse

def setup_logging():
    """Setup logging configuration."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)

def clean_city_name(city_name: str) -> str:
    """Clean city name from encoding issues and normalize."""
    # Handle encoding issues in city names
    cleaned = city_name.replace('ï½', 'Å').replace('ï¿½', 'Å')
    cleaned = cleaned.replace('ï¿½', 'Ä').replace('ï¿½', 'Ö')
    return cleaned.strip()

def clean_summary(summary_value) -> str:
    """Clean business summary, handling nan values and empty strings."""
    if pd.isna(summary_value) or summary_value is None:
        return ''
    
    summary_str = str(summary_value).strip()
    
    # Handle common "nan" representations
    if summary_str.lower() in ['nan', 'null', 'none', '']:
        return ''
    
    return summary_str

def parse_services(row: pd.Series) -> Dict[str, bool]:
    """Parse service offerings from boolean columns."""
    services = {
        'trädfällning': bool(row.get('offers_trädfällning', False)),
        'stubbfräsning': bool(row.get('offers_stubbfräsning', False)), 
        'beskärning': bool(row.get('offers_beskärning', False)),
        'häckklippning': bool(row.get('offers_häckklippning', False)),
        'bortforsling': bool(row.get('offers_bortforsling', False)),
        'kostnadsfri_offert': bool(row.get('offers_kostnadsfri_offert', False))
    }
    return services

def parse_contact_info(row: pd.Series) -> Dict[str, Any]:
    """Parse contact information (excluding phone numbers for GDPR compliance)."""
    contact = {}
    
    # Parse emails
    emails = []
    if pd.notna(row.get('emails')):
        email_str = str(row['emails']).strip()
        if email_str:
            emails = [email.strip() for email in email_str.split(';') if email.strip()]
    
    # Parse scraped emails if available
    if pd.notna(row.get('scraped_emails')):
        scraped_str = str(row['scraped_emails']).strip()
        if scraped_str:
            scraped_emails = [email.strip() for email in scraped_str.split(';') if email.strip()]
            # Combine and deduplicate emails
            all_emails = list(set(emails + scraped_emails))
            emails = all_emails
    
    contact['emails'] = emails
    
    # Phone numbers excluded for GDPR compliance - we cannot verify if they're personal or business
    # contact['phones'] = []  # Explicitly excluded
    
    # Website
    contact['website'] = str(row.get('website', '')).strip() if pd.notna(row.get('website')) else ''
    
    return contact

def generate_google_maps_search_url(street: str, postal_code: str, city: str) -> str:
    """Generate Google Maps search URL for an address."""
    # Combine address components, filtering out empty ones
    address_parts = []
    
    if street.strip():
        address_parts.append(street.strip())
    if postal_code.strip():
        address_parts.append(postal_code.strip())
    if city.strip():
        address_parts.append(city.strip())
    
    if not address_parts:
        return ''
    
    # Join address parts with comma and encode for URL
    full_address = ', '.join(address_parts)
    encoded_address = urllib.parse.quote_plus(full_address)
    
    # Create Google Maps search URL
    return f"https://www.google.com/maps/search/{encoded_address}"

def convert_company_row(row: pd.Series) -> Dict[str, Any]:
    """Convert a single company row to JSON format."""
    # Handle coordinates
    latitude = None
    longitude = None
    
    if pd.notna(row.get('latitude')) and pd.notna(row.get('longitude')):
        try:
            latitude = float(row.get('latitude'))
            longitude = float(row.get('longitude'))
        except (ValueError, TypeError):
            latitude = None
            longitude = None
    
    # Extract address components for URL generation
    street = str(row.get('gatuadress', '')).strip()
    postal_code = str(row.get('postnummer', '')).strip()
    city = clean_city_name(str(row.get('postort', '')))
    
    company = {
        'name': str(row.get('organisationsnamn_bv_ren', '')).strip(),
        'address': {
            'street': street,
            'postal_code': postal_code,
            'city': city,
        },
        'coordinates': {
            'latitude': latitude,
            'longitude': longitude,
            'has_exact_location': latitude is not None and longitude is not None
        },
        'description': str(row.get('verksamhetsbeskrivning', '')).strip(),
        'summary': clean_summary(row.get('business_summary', '')),
        'services': parse_services(row),
        'contact': parse_contact_info(row),
        'urls': {
            'google_search': str(row.get('google_search_url', '')).strip(),
            'google_maps': generate_google_maps_search_url(street, postal_code, city)
        },
        'ai_info': {
            'model_used': clean_summary(row.get('ai_model_used', '')),
            'content_source': clean_summary(row.get('content_source', ''))
        }
    }
    
    return company

def extract_city_info(csv_filename: str) -> Dict[str, Any]:
    """Extract city information from CSV filename."""
    # Parse filename patterns in order of preference:
    
    # 1. AI summarized: NNN_CITYNAME_X_companies_ai_summarized_TIMESTAMP.csv
    match = re.match(r'(\d+)_([^_]+)_(\d+)_companies_ai_summarized_(\d+_\d+)\.csv', csv_filename)
    if match:
        city_code, city_name, company_count, timestamp = match.groups()
        return {
            'code': city_code,
            'name': clean_city_name(city_name),
            'company_count': int(company_count),
            'last_updated': timestamp
        }
    
    # 2. MERGED files: NNN_CITYNAME_X_companies_merged_TIMESTAMP.csv
    match = re.match(r'(\d+|NEW)_([^_]+)_(\d+)_companies_merged_(\d+_\d+)\.csv', csv_filename)
    if match:
        city_code, city_name, company_count, timestamp = match.groups()
        return {
            'code': city_code,
            'name': clean_city_name(city_name),
            'company_count': int(company_count),
            'last_updated': timestamp
        }
    
    # 3. ANALYZED files: NNN_CITYNAME_X_companies_analyzed_TIMESTAMP.csv
    match = re.match(r'(\d+|NEW)_([^_]+)_(\d+)_companies_analyzed_(\d+_\d+)\.csv', csv_filename)
    if match:
        city_code, city_name, company_count, timestamp = match.groups()
        return {
            'code': city_code,
            'name': clean_city_name(city_name),
            'company_count': int(company_count),
            'last_updated': timestamp
        }
    
    # 4. ENHANCED files: NNN_CITYNAME_X_companies_enhanced_TIMESTAMP.csv  
    match = re.match(r'(\d+|NEW)_([^_]+)_(\d+)_companies_enhanced_(\d+_\d+)\.csv', csv_filename)
    if match:
        city_code, city_name, company_count, timestamp = match.groups()
        return {
            'code': city_code,
            'name': clean_city_name(city_name),
            'company_count': int(company_count),
            'last_updated': timestamp
        }
    
    # 5. Basic format: NNN_CITYNAME_X_companies_TIMESTAMP.csv
    match = re.match(r'(\d+)_([^_]+)_(\d+)_companies_(\d+_\d+)\.csv', csv_filename)
    if match:
        city_code, city_name, company_count, timestamp = match.groups()
        return {
            'code': city_code,
            'name': clean_city_name(city_name),
            'company_count': int(company_count),
            'last_updated': timestamp
        }
    
    # 6. Fallback parsing for unknown formats
    parts = csv_filename.replace('.csv', '').split('_')
    if len(parts) >= 2:
        return {
            'code': parts[0] if parts[0].isdigit() else '000',
            'name': clean_city_name(parts[1]),
            'company_count': 0,
            'last_updated': 'unknown'
        }
    
    return {
        'code': '000',
        'name': 'Unknown',
        'company_count': 0,
        'last_updated': 'unknown'
    }

def convert_csv_to_json(csv_file_path: str, output_dir: str = "website_data") -> str:
    """Convert a single CSV file to JSON format."""
    logger = setup_logging()
    
    try:
        # Read CSV file
        df = pd.read_csv(csv_file_path, encoding='utf-8', dtype={'phones': str})
        logger.info(f"Loaded {len(df)} companies from {csv_file_path}")
        
        # Extract city info from filename
        csv_filename = os.path.basename(csv_file_path)
        city_info = extract_city_info(csv_filename)
        
        # Convert companies
        all_companies = []
        for _, row in df.iterrows():
            company = convert_company_row(row)
            all_companies.append(company)
        
        # Sort companies: those with AI summaries first, those without at the bottom
        all_companies.sort(key=lambda c: (not c['summary'], c['name'].lower()))
        logger.info(f"Sorted companies: {sum(1 for c in all_companies if c['summary'])} with summaries, {sum(1 for c in all_companies if not c['summary'])} without")
        
        # Separate companies with exact coordinates for map display
        companies_with_coordinates = [c for c in all_companies if c['coordinates']['has_exact_location']]
        
        # Create city data structure
        city_data = {
            'city': city_info,
            'companies': all_companies,  # All companies for listings
            'map_companies': companies_with_coordinates,  # Only companies with coordinates for map
            'stats': {
                'total_companies': len(all_companies),
                'companies_on_map': len(companies_with_coordinates),
                'services_offered': {
                    'trädfällning': sum(1 for c in all_companies if c['services']['trädfällning']),
                    'stubbfräsning': sum(1 for c in all_companies if c['services']['stubbfräsning']),
                    'beskärning': sum(1 for c in all_companies if c['services']['beskärning']),
                    'häckklippning': sum(1 for c in all_companies if c['services']['häckklippning']),
                    'bortforsling': sum(1 for c in all_companies if c['services']['bortforsling']),
                    'kostnadsfri_offert': sum(1 for c in all_companies if c['services']['kostnadsfri_offert'])
                },
                'contact_info': {
                    'with_website': sum(1 for c in all_companies if c['contact']['website']),
                    'with_email': sum(1 for c in all_companies if c['contact']['emails'])
                },
                'location_info': {
                    'with_exact_coordinates': len(companies_with_coordinates),
                    'geocoding_coverage': f"{(len(companies_with_coordinates) / len(all_companies) * 100):.1f}%" if all_companies else "0%"
                }
            }
        }
        
        # Create output directory
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        # Generate output filename
        city_name_clean = re.sub(r'[^a-zA-Z0-9]', '_', city_info['name'].lower())
        output_file = output_path / f"{city_name_clean}.json"
        
        # Write JSON file
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(city_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Successfully converted to {output_file}")
        logger.info(f"City: {city_info['name']} ({len(all_companies)} total companies, {len(companies_with_coordinates)} with coordinates for map)")
        
        return str(output_file)
        
    except Exception as e:
        logger.error(f"Error converting {csv_file_path}: {e}")
        raise

def get_curated_city_names(base_dir: Path) -> Set[str]:
    """Get the set of original curated city names from the Cities_curated directory."""
    cities_curated_dir = base_dir / "data" / "processed" / "Cities_curated"
    
    if not cities_curated_dir.exists():
        # Fallback to Cities directory if Cities_curated doesn't exist
        cities_dir = base_dir / "data" / "processed" / "Cities"
        if not cities_dir.exists():
            return set()
        cities_curated_dir = cities_dir
    
    curated_cities = set()
    csv_files = list(cities_curated_dir.glob("*.csv"))
    
    for csv_file in csv_files:
        # Parse filename patterns for both directories:
        # Cities_curated: NNN_CITYNAME_X_companies_TIMESTAMP_discovered_TIMESTAMP.csv
        # Cities (fallback): NNN_CITYNAME_X_companies_TIMESTAMP.csv
        
        # Try curated format first
        match = re.match(r'(\d+)_([^_]+)_(\d+)_companies_\d+_\d+_discovered_\d+_\d+\.csv', csv_file.name)
        if match:
            city_name = match.group(2)
            curated_cities.add(city_name.upper())
            continue
            
        # Try basic format as fallback
        match = re.match(r'(\d+)_([^_]+)_(\d+)_companies_(\d+_\d+)\.csv', csv_file.name)
        if match:
            city_name = match.group(2)
            curated_cities.add(city_name.upper())
    
    return curated_cities

def get_allowed_regions() -> Set[str]:
    """Get the set of allowed regional names that can be included even if not originally curated."""
    # Swedish counties/regions and geographic areas that are okay to include
    allowed_regions = {
        # Counties (Län)
        'SKANE', 'SKÅNE',
        'VASTERGOTLAND', 'VÄSTERGÖTLAND', 
        'OSTERGOTLAND', 'ÖSTERGÖTLAND',
        'STOCKHOLM',  # County, not just city
        'UPPSALA',    # County, not just city
        'SODERMANLAND', 'SÖDERMANLAND',
        'OSTERGOTLAND', 'ÖSTERGÖTLAND',
        'JONKOPING', 'JÖNKÖPING',
        'KRONOBERG',
        'KALMAR',
        'GOTLAND',
        'BLEKINGE',
        'HALLAND',
        'VASTRA', 'VÄSTRA',
        'VARMLAND', 'VÄRMLAND',
        'OREBRO', 'ÖREBRO',
        'VASTMANLAND', 'VÄSTMANLAND',
        'DALARNA',
        'GAVLEBORG', 'GÄVLEBORG',
        'VASTERNORRLAND', 'VÄSTERNORRLAND',
        'JAMTLAND', 'JÄMTLAND',
        'VASTERBOTTEN', 'VÄSTERBOTTEN',
        'NORRBOTTEN',
        
        # Geographic regions
        'NORRLAND',
        'SVEALAND',
        'GOTALAND', 'GÖTALAND',
        'MEDELPAD',
        'HARJEDALEN', 'HÄRJEDALEN',
        'BOHUSLÄN', 'BOHUSLAN',
        'DALSLAND',
        
        # Multi-word regions
        'VASTRA_GOTALAND', 'VÄSTRA_GÖTALAND',
        'VASTRA_FRÖLUNDA', 'VÄSTRA_FRÖLUNDA', # This is actually a district, but might appear
        'OSTRA', 'ÖSTRA',  # Eastern regions
        'NORRA',  # Northern regions
        'SODRA', 'SÖDRA',  # Southern regions
    }
    
    return allowed_regions

def is_allowed_region_or_curated(city_name: str, curated_cities: Set[str], allowed_regions: Set[str]) -> bool:
    """Check if a city name is either curated or an allowed region."""
    city_upper = city_name.upper()
    city_normalized = city_upper.replace('Å', 'A').replace('Ä', 'A').replace('Ö', 'O')
    
    # Check if it's a curated city
    if city_upper in curated_cities or city_normalized in curated_cities:
        return True
    
    # Check if it's an allowed region
    if city_upper in allowed_regions or city_normalized in allowed_regions:
        return True
    
    # Check if it contains a region name (for compound names)
    for region in allowed_regions:
        if region in city_upper or region in city_normalized:
            return True
    
    return False

def get_best_city_files(base_dir: Path, curated_only: bool = False) -> List[Path]:
    """Get the best available file for each city, prioritizing merged > ai_summarized > analyzed > enhanced."""
    logger = setup_logging()
    
    # Get curated city names and allowed regions if filtering is enabled
    curated_cities = set()
    allowed_regions = set()
    if curated_only:
        curated_cities = get_curated_city_names(base_dir)
        allowed_regions = get_allowed_regions()
        logger.info(f"Filtering to {len(curated_cities)} manually reviewed cities + {len(allowed_regions)} allowed regions")
    
    # Define search directories in order of preference
    search_dirs = [
        base_dir / "data" / "processed" / "Cities_enhanced",  # Contains merged, analyzed, enhanced files
        base_dir / "data" / "processed" / "Cities_ai_summarized",  # AI summarized files
        base_dir / "data" / "processed" / "Cities"  # Basic files
    ]
    
    city_files = {}  # city_name -> (priority, file_path)
    
    # Define file type priorities (lower number = higher priority)
    file_priorities = {
        'merged': 1,
        'ai_summarized': 2,
        'analyzed': 3,
        'enhanced': 4,
        'basic': 5
    }
    
    for search_dir in search_dirs:
        if not search_dir.exists():
            continue
            
        csv_files = list(search_dir.glob("*.csv"))
        logger.info(f"Checking {len(csv_files)} files in {search_dir.name}")
        
        for csv_file in csv_files:
            # Skip archived files
            if 'archived' in str(csv_file):
                continue
                
            filename = csv_file.name
            
            # Determine file type and extract city name
            file_type = 'basic'
            city_name = None
            
            if '_merged_' in filename:
                file_type = 'merged'
                match = re.match(r'(\d+|NEW)_([^_]+)_\d+_companies_merged_', filename)
                city_name = match.group(2) if match else None
            elif '_ai_summarized_' in filename:
                file_type = 'ai_summarized'  
                match = re.match(r'(\d+)_([^_]+)_\d+_companies_ai_summarized_', filename)
                city_name = match.group(2) if match else None
            elif '_analyzed_' in filename:
                file_type = 'analyzed'
                match = re.match(r'(\d+|NEW)_([^_]+)_\d+_companies_analyzed_', filename)
                city_name = match.group(2) if match else None
            elif '_enhanced_' in filename:
                file_type = 'enhanced'
                match = re.match(r'(\d+|NEW)_([^_]+)_\d+_companies_enhanced_', filename)
                city_name = match.group(2) if match else None
            else:
                # Basic format
                match = re.match(r'(\d+)_([^_]+)_\d+_companies_', filename)
                city_name = match.group(2) if match else None
            
            if city_name:
                # Apply curated cities + allowed regions filter if enabled
                if curated_only:
                    if not is_allowed_region_or_curated(city_name, curated_cities, allowed_regions):
                        logger.debug(f"Skipping non-curated city: {city_name} (not in curated list or allowed regions)")
                        continue
                    else:
                        logger.debug(f"Including city: {city_name} (curated or allowed region)")
                
                priority = file_priorities.get(file_type, 10)
                
                # Only use this file if it has higher priority (lower number)
                if city_name not in city_files or priority < city_files[city_name][0]:
                    city_files[city_name] = (priority, csv_file)
                    logger.debug(f"Best file for {city_name}: {filename} (type: {file_type})")
    
    # Extract just the file paths, sorted by city name
    best_files = [file_path for _, file_path in sorted(city_files.values(), key=lambda x: x[1].name)]
    
    logger.info(f"Selected {len(best_files)} best files from {len(city_files)} cities")
    return best_files

def convert_all_csv_files(input_dir: str = None, output_dir: str = None, curated_only: bool = False):
    """Convert all CSV files, automatically selecting the best available file for each city."""
    logger = setup_logging()
    
    # Set default paths relative to project root
    base_dir = Path(__file__).parent.parent
    
    if output_dir is None:
        # Output directly to the website's data directory
        website_data_dir = Path("/Users/linneuskarlsson/Documents/företagsdatabas/arborist-directory/src/data/website_data")
        output_dir = str(website_data_dir)
    
    # Get the best files for each city automatically
    if input_dir is None:
        csv_files = get_best_city_files(base_dir, curated_only=curated_only)
    else:
        # Use specified directory
        input_path = Path(input_dir)
        if not input_path.exists():
            logger.error(f"Input directory {input_dir} does not exist")
            return
        csv_files = list(input_path.glob("*.csv"))
    
    if not csv_files:
        logger.warning("No CSV files found to convert")
        return
    
    logger.info(f"Converting {len(csv_files)} CSV files to JSON")
    
    converted_files = []
    for csv_file in csv_files:
        try:
            output_file = convert_csv_to_json(str(csv_file), output_dir)
            converted_files.append(output_file)
            logger.info(f"✅ Converted: {csv_file.name}")
        except Exception as e:
            logger.error(f"Failed to convert {csv_file}: {e}")
    
    # Create index file with all cities
    if converted_files:
        create_cities_index(converted_files, output_dir)
    
    logger.info(f"Conversion complete! {len(converted_files)} files created in {output_dir}/")

def create_cities_index(json_files: List[str], output_dir: str):
    """Create an index file with all available cities."""
    logger = setup_logging()
    
    cities_index = {
        'cities': [],
        'total_cities': 0,
        'last_updated': pd.Timestamp.now().isoformat()
    }
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                city_data = json.load(f)
            
            city_info = {
                'name': city_data['city']['name'],
                'code': city_data['city']['code'],
                'company_count': city_data['stats']['total_companies'],
                'data_file': os.path.basename(json_file)
            }
            cities_index['cities'].append(city_info)
            
        except Exception as e:
            logger.error(f"Error reading {json_file} for index: {e}")
    
    cities_index['total_cities'] = len(cities_index['cities'])
    
    # Sort cities by name
    cities_index['cities'].sort(key=lambda x: x['name'])
    
    # Write index file
    index_file = Path(output_dir) / "cities_index.json"
    with open(index_file, 'w', encoding='utf-8') as f:
        json.dump(cities_index, f, indent=2, ensure_ascii=False)
    
    logger.info(f"Created cities index: {index_file}")

def main():
    """Main function with command-line argument parsing."""
    parser = argparse.ArgumentParser(
        description='Convert CSV files to JSON format for the arborist directory website',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python convert_csv_to_json.py                    # Convert all available files
  python convert_csv_to_json.py --curated-only     # Convert only manually reviewed cities + regions
  python convert_csv_to_json.py --input-dir ./data # Convert files from specific directory
  python convert_csv_to_json.py --output-dir ./out # Output to specific directory
        """
    )
    
    parser.add_argument(
        '--curated-only', 
        action='store_true',
        help='Only convert cities from Cities_curated directory (manually reviewed cities) OR allowed regions (excludes specific NEW cross-city discoveries, but allows regions like Skåne)'
    )
    
    parser.add_argument(
        '--input-dir',
        type=str,
        help='Input directory containing CSV files (overrides automatic file selection)'
    )
    
    parser.add_argument(
        '--output-dir',
        type=str,
        help='Output directory for JSON files (default: website data directory)'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    try:
        if args.curated_only:
            logger.info("Starting CSV to JSON conversion for CURATED CITIES ONLY")
        else:
            logger.info("Starting CSV to JSON conversion for directory website")
            
        convert_all_csv_files(
            input_dir=args.input_dir,
            output_dir=args.output_dir,
            curated_only=args.curated_only
        )
        logger.info("Conversion completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("Conversion interrupted by user")
    except Exception as e:
        logger.error(f"Conversion failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()