#!/usr/bin/env python3
"""
Geocoding Module for Swedish Address Geocoding
Converts Swedish addresses to latitude/longitude coordinates using multiple geocoding services.
"""

import requests
import time
import json
import logging
import os
from typing import Dict, List, Optional, Tuple, Union
from pathlib import Path
from dataclasses import dataclass
from urllib.parse import quote
import re

@dataclass
class GeocodingResult:
    """Result of a geocoding operation."""
    success: bool
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    formatted_address: Optional[str] = None
    confidence: Optional[str] = None
    error_message: Optional[str] = None
    service_used: Optional[str] = None

class SwedishGeocoder:
    """Swedish address geocoder with multiple service support."""
    
    def __init__(self, cache_file: Optional[str] = None):
        self.setup_logging()
        
        # Initialize cache
        self.cache_file = cache_file or Path(__file__).parent.parent / "data" / "geocoding_cache.json"
        self.cache = self.load_cache()
        
        # Service configurations
        self.services = {
            'nominatim': {
                'base_url': 'https://nominatim.openstreetmap.org/search',
                'rate_limit': 1.0,  # 1 request per second
                'enabled': True
            },
            'google': {
                'base_url': 'https://maps.googleapis.com/maps/api/geocode/json',
                'rate_limit': 0.1,  # 10 requests per second (if you have API key)
                'enabled': bool(os.getenv('GOOGLE_MAPS_API_KEY')),
                'api_key': os.getenv('GOOGLE_MAPS_API_KEY')
            }
        }
        
        # Headers for requests
        self.headers = {
            'User-Agent': 'Swedish Arborist Directory Geocoder (contact@example.com)'
        }
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        # Statistics
        self.stats = {
            'total_requests': 0,
            'cache_hits': 0,
            'successful_geocodes': 0,
            'failed_geocodes': 0,
            'by_service': {}
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "geocoding.log"
        log_file.parent.mkdir(exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def load_cache(self) -> Dict[str, Dict]:
        """Load geocoding cache from file."""
        try:
            if Path(self.cache_file).exists():
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    cache = json.load(f)
                    self.logger.info(f"Loaded geocoding cache with {len(cache)} entries")
                    return cache
        except Exception as e:
            self.logger.warning(f"Error loading cache: {e}")
        
        return {}
    
    def save_cache(self):
        """Save geocoding cache to file."""
        try:
            Path(self.cache_file).parent.mkdir(exist_ok=True)
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(self.cache, f, indent=2, ensure_ascii=False)
            self.logger.debug(f"Saved geocoding cache with {len(self.cache)} entries")
        except Exception as e:
            self.logger.error(f"Error saving cache: {e}")
    
    def normalize_swedish_address(self, address: str, postal_code: str, city: str) -> str:
        """Normalize Swedish address for geocoding."""
        if not address or not city:
            return ""
        
        # Clean up the address components
        address = address.strip()
        postal_code = postal_code.strip() if postal_code else ""
        city = city.strip().title()
        
        # Handle common Swedish address patterns
        # Remove apartment numbers (e.g., "Storgatan 15 lgh 1201" -> "Storgatan 15")
        address = re.sub(r'\s+(lgh|lägenhet|apt)\s*\d+.*$', '', address, flags=re.IGNORECASE)
        
        # Remove box numbers (e.g., "Box 123" addresses)
        if re.match(r'^\s*(box|pb)\s*\d+', address, flags=re.IGNORECASE):
            return f"{city}, Sweden"
        
        # Construct full address
        if postal_code:
            full_address = f"{address}, {postal_code} {city}, Sweden"
        else:
            full_address = f"{address}, {city}, Sweden"
        
        return full_address
    
    def get_cache_key(self, address: str, postal_code: str, city: str) -> str:
        """Generate cache key for address."""
        normalized = self.normalize_swedish_address(address, postal_code, city)
        return normalized.lower().strip()
    
    def respect_rate_limit(self, service: str):
        """Respect rate limits for geocoding services."""
        if service in self.services:
            delay = self.services[service]['rate_limit']
            time.sleep(delay)
    
    def geocode_with_nominatim(self, full_address: str) -> GeocodingResult:
        """Geocode address using OpenStreetMap Nominatim."""
        try:
            self.respect_rate_limit('nominatim')
            
            params = {
                'q': full_address,
                'format': 'json',
                'limit': 1,
                'countrycodes': 'se',  # Limit to Sweden
                'addressdetails': 1
            }
            
            response = self.session.get(
                self.services['nominatim']['base_url'], 
                params=params,
                timeout=10
            )
            response.raise_for_status()
            
            data = response.json()
            
            if data and len(data) > 0:
                result = data[0]
                return GeocodingResult(
                    success=True,
                    latitude=float(result['lat']),
                    longitude=float(result['lon']),
                    formatted_address=result.get('display_name'),
                    confidence=result.get('class', 'unknown'),
                    service_used='nominatim'
                )
            else:
                return GeocodingResult(
                    success=False,
                    error_message="No results found",
                    service_used='nominatim'
                )
                
        except Exception as e:
            return GeocodingResult(
                success=False,
                error_message=str(e),
                service_used='nominatim'
            )
    
    def geocode_with_google(self, full_address: str) -> GeocodingResult:
        """Geocode address using Google Maps Geocoding API."""
        if not self.services['google']['enabled']:
            return GeocodingResult(
                success=False,
                error_message="Google Maps API key not configured",
                service_used='google'
            )
        
        try:
            self.respect_rate_limit('google')
            
            params = {
                'address': full_address,
                'region': 'se',  # Bias towards Sweden
                'key': self.services['google']['api_key']
            }
            
            response = self.session.get(
                self.services['google']['base_url'],
                params=params,
                timeout=10
            )
            response.raise_for_status()
            
            data = response.json()
            
            if data['status'] == 'OK' and data['results']:
                result = data['results'][0]
                location = result['geometry']['location']
                
                return GeocodingResult(
                    success=True,
                    latitude=location['lat'],
                    longitude=location['lng'],
                    formatted_address=result['formatted_address'],
                    confidence=result['geometry'].get('location_type', 'unknown'),
                    service_used='google'
                )
            else:
                return GeocodingResult(
                    success=False,
                    error_message=f"Google API error: {data.get('status', 'unknown')}",
                    service_used='google'
                )
                
        except Exception as e:
            return GeocodingResult(
                success=False,
                error_message=str(e),
                service_used='google'
            )
    
    def geocode_address(
        self, 
        address: str, 
        postal_code: str = "", 
        city: str = "",
        preferred_service: str = 'nominatim'
    ) -> GeocodingResult:
        """
        Geocode a Swedish address to latitude/longitude coordinates.
        
        Args:
            address: Street address
            postal_code: Postal code  
            city: City name
            preferred_service: Preferred geocoding service ('nominatim' or 'google')
            
        Returns:
            GeocodingResult with coordinates and metadata
        """
        self.stats['total_requests'] += 1
        
        # Check cache first
        cache_key = self.get_cache_key(address, postal_code, city)
        if cache_key in self.cache:
            self.stats['cache_hits'] += 1
            cached = self.cache[cache_key]
            self.logger.debug(f"Cache hit for: {address}, {city}")
            return GeocodingResult(**cached)
        
        # Normalize address
        full_address = self.normalize_swedish_address(address, postal_code, city)
        if not full_address:
            result = GeocodingResult(
                success=False,
                error_message="Invalid or incomplete address"
            )
            self.cache[cache_key] = result.__dict__
            return result
        
        self.logger.info(f"Geocoding: {full_address}")
        
        # Try services in order of preference
        services_to_try = [preferred_service]
        if preferred_service == 'nominatim':
            services_to_try.append('google')
        else:
            services_to_try.append('nominatim')
        
        result = None
        for service in services_to_try:
            if not self.services[service]['enabled']:
                continue
                
            try:
                if service == 'nominatim':
                    result = self.geocode_with_nominatim(full_address)
                elif service == 'google':
                    result = self.geocode_with_google(full_address)
                
                # Update statistics
                service_stats = self.stats['by_service'].setdefault(service, {
                    'requests': 0, 'successes': 0, 'failures': 0
                })
                service_stats['requests'] += 1
                
                if result.success:
                    service_stats['successes'] += 1
                    self.stats['successful_geocodes'] += 1
                    self.logger.info(f"✅ Geocoded with {service}: {result.latitude:.6f}, {result.longitude:.6f}")
                    break
                else:
                    service_stats['failures'] += 1
                    self.logger.warning(f"❌ Failed with {service}: {result.error_message}")
                    
            except Exception as e:
                self.logger.error(f"Error with {service}: {e}")
                continue
        
        # If all services failed, return the last result
        if not result or not result.success:
            self.stats['failed_geocodes'] += 1
            result = result or GeocodingResult(
                success=False,
                error_message="All geocoding services failed"
            )
        
        # Cache the result
        self.cache[cache_key] = result.__dict__
        
        # Save cache periodically
        if self.stats['total_requests'] % 10 == 0:
            self.save_cache()
        
        return result
    
    def geocode_batch(
        self, 
        addresses: List[Tuple[str, str, str]], 
        preferred_service: str = 'nominatim'
    ) -> List[GeocodingResult]:
        """
        Geocode multiple addresses in batch.
        
        Args:
            addresses: List of (address, postal_code, city) tuples
            preferred_service: Preferred geocoding service
            
        Returns:
            List of GeocodingResult objects
        """
        results = []
        total = len(addresses)
        
        self.logger.info(f"Starting batch geocoding of {total} addresses")
        
        for i, (address, postal_code, city) in enumerate(addresses, 1):
            try:
                result = self.geocode_address(address, postal_code, city, preferred_service)
                results.append(result)
                
                # Progress reporting
                if i % 5 == 0 or i == total:
                    success_rate = (self.stats['successful_geocodes'] / self.stats['total_requests']) * 100
                    self.logger.info(f"Progress: {i}/{total} ({(i/total)*100:.1f}%) - Success rate: {success_rate:.1f}%")
                    
            except KeyboardInterrupt:
                self.logger.info("Batch geocoding interrupted by user")
                break
            except Exception as e:
                self.logger.error(f"Error geocoding address {i}: {e}")
                results.append(GeocodingResult(
                    success=False,
                    error_message=str(e)
                ))
        
        # Save final cache
        self.save_cache()
        
        self.logger.info(f"Batch geocoding complete: {len([r for r in results if r.success])}/{len(results)} successful")
        return results
    
    def get_statistics(self) -> Dict:
        """Get geocoding statistics."""
        if self.stats['total_requests'] > 0:
            success_rate = (self.stats['successful_geocodes'] / self.stats['total_requests']) * 100
            cache_hit_rate = (self.stats['cache_hits'] / self.stats['total_requests']) * 100
        else:
            success_rate = 0
            cache_hit_rate = 0
        
        return {
            **self.stats,
            'success_rate': f"{success_rate:.1f}%",
            'cache_hit_rate': f"{cache_hit_rate:.1f}%",
            'cache_entries': len(self.cache)
        }
    
    def __del__(self):
        """Save cache on destruction."""
        try:
            self.save_cache()
        except:
            pass

def main():
    """Test the geocoder with some sample addresses."""
    geocoder = SwedishGeocoder()
    
    test_addresses = [
        ("Storgatan 15", "11322", "Stockholm"),
        ("Drottninggatan 42", "41114", "Göteborg"), 
        ("Malmskillnadsgatan 32", "11151", "Stockholm"),
        ("Järnvägsgatan 8", "44130", "Alingsås")
    ]
    
    print("Testing Swedish Geocoder...")
    print("=" * 50)
    
    for address, postal_code, city in test_addresses:
        result = geocoder.geocode_address(address, postal_code, city)
        
        if result.success:
            print(f"✅ {address}, {city}")
            print(f"   📍 {result.latitude:.6f}, {result.longitude:.6f}")
            print(f"   🔧 Service: {result.service_used}")
        else:
            print(f"❌ {address}, {city}")
            print(f"   🚫 Error: {result.error_message}")
        print()
    
    # Print statistics
    stats = geocoder.get_statistics()
    print("Statistics:")
    print("=" * 50)
    for key, value in stats.items():
        if key != 'by_service':
            print(f"{key}: {value}")
    
    if stats['by_service']:
        print("\nBy service:")
        for service, service_stats in stats['by_service'].items():
            print(f"  {service}: {service_stats}")

if __name__ == "__main__":
    main()