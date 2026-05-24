import os
import sys
import csv
import django

# Setup Django environment
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'app.settings')
django.setup()

from api.models import FuelStation

def run():
    print("Loading US Cities database...")
    city_coords = {}
    with open('us_cities.csv', mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            city = row['CITY'].strip().upper()
            state = row['STATE_CODE'].strip().upper()
            lat = float(row['LATITUDE'])
            lon = float(row['LONGITUDE'])
            city_coords[(city, state)] = (lat, lon)
            
    print(f"Loaded {len(city_coords)} unique cities.")

    print("Processing Fuel Stations...")
    inserted_count = 0
    skipped_count = 0
    
    # Delete existing data to prevent duplicates on rerun
    FuelStation.objects.all().delete()
    
    stations_to_create = []

    with open('fuel-prices-for-be-assessment.csv', mode='r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            city = row['City'].strip().upper()
            state = row['State'].strip().upper()
            
            coords = city_coords.get((city, state))
            if coords:
                lat, lon = coords
            else:
                # Fallback, just skip if we don't have coords to keep it simple and accurate
                skipped_count += 1
                continue
                
            station = FuelStation(
                opis_truckstop_id=int(row['OPIS Truckstop ID']),
                truckstop_name=row['Truckstop Name'],
                address=row['Address'],
                city=row['City'],
                state=row['State'],
                rack_id=int(row['Rack ID']),
                retail_price=float(row['Retail Price']),
                latitude=lat,
                longitude=lon
            )
            stations_to_create.append(station)
            inserted_count += 1
            
    # Bulk create
    FuelStation.objects.bulk_create(stations_to_create, ignore_conflicts=True)
    print(f"Successfully loaded {inserted_count} stations. Skipped {skipped_count} stations due to missing coordinates.")

if __name__ == '__main__':
    run()
