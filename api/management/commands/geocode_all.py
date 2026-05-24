import time
from django.core.management.base import BaseCommand
from geopy.geocoders import Nominatim
from api.models import FuelStation

class Command(BaseCommand):
    help = 'Geocode all fuel stations that do not have an exact location yet.'

    def handle(self, *args, **kwargs):
        stations = FuelStation.objects.filter(exact_location=False)
        total = stations.count()
        
        self.stdout.write(self.style.WARNING(f'Found {total} stations to geocode. This may take a while...'))
        
        geolocator = Nominatim(user_agent="fuel_optimization_api_batch")
        
        processed = 0
        success = 0
        
        for station in stations:
            time.sleep(1) # Respect Nominatim limits
            try:
                query_name = station.truckstop_name.split('#')[0].strip()
                location = geolocator.geocode(f"{query_name}, {station.city}, {station.state}", country_codes='US')
                
                if not location:
                    location = geolocator.geocode(f"{station.address}, {station.city}, {station.state}", country_codes='US')
                
                if location:
                    station.latitude = location.latitude
                    station.longitude = location.longitude
                    success += 1
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'Error geocoding {station.truckstop_name}: {e}'))
                pass
                
            station.exact_location = True
            station.save()
            
            processed += 1
            if processed % 50 == 0:
                self.stdout.write(self.style.SUCCESS(f'Processed {processed}/{total} stations...'))
                
        self.stdout.write(self.style.SUCCESS(f'Finished geocoding! Successfully updated {success} out of {total} stations.'))
