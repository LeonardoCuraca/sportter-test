import requests
import math
from typing import List, Dict
from api.models import FuelStation

# Constants
OSRM_BASE_URL = "http://router.project-osrm.org/route/v1/driving/"
MAX_RANGE = 500
MPG = 10
METERS_TO_MILES = 0.000621371

def haversine(lat1, lon1, lat2, lon2):
    """Calculate the great circle distance between two points on the earth (in miles)"""
    R = 3958.8 # Radius of earth in miles
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2) * math.sin(dlat/2) + \
        math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * \
        math.sin(dlon/2) * math.sin(dlon/2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

def get_route(start_coords: tuple, end_coords: tuple):
    """
    Get the route from OSRM.
    Coords are (lat, lon). OSRM expects {lon},{lat}.
    """
    coord_str = f"{start_coords[1]},{start_coords[0]};{end_coords[1]},{end_coords[0]}"
    url = f"{OSRM_BASE_URL}{coord_str}?geometries=geojson&overview=full"
    
    response = requests.get(url)
    if response.status_code != 200:
        raise Exception(f"OSRM API error: {response.text}")
        
    data = response.json()
    if data['code'] != 'Ok':
        raise Exception(f"OSRM Routing failed: {data['code']}")
        
    route = data['routes'][0]
    geometry = route['geometry']
    total_distance_miles = route['distance'] * METERS_TO_MILES
    
    return geometry, total_distance_miles

def get_stations_along_route(geometry: dict, max_distance_miles: float = 2.0):
    """
    Find stations that are near the route.
    geometry is a GeoJSON LineString.
    Returns a list of tuples: (station_obj, distance_along_route)
    """
    # 1. Get bounding box of the route to pre-filter stations
    coords = geometry['coordinates'] # List of [lon, lat]
    min_lon = min(c[0] for c in coords)
    max_lon = max(c[0] for c in coords)
    min_lat = min(c[1] for c in coords)
    max_lat = max(c[1] for c in coords)
    
    margin = 0.5 # rough degree margin (~35 miles)
    
    # Query database
    candidate_stations = FuelStation.objects.filter(
        latitude__gte=min_lat - margin,
        latitude__lte=max_lat + margin,
        longitude__gte=min_lon - margin,
        longitude__lte=max_lon + margin
    )

    print(f'Total stations in bounding box: {candidate_stations.count()}')
    
    valid_stations = []
    discarded_stations = []
    
    # Pre-calculate distances along route for each point
    from scipy.spatial import cKDTree
    
    route_points_array = []
    route_dist_along = []
    current_dist = 0.0
    
    for i in range(len(coords)):
        lon, lat = coords[i]
        if i > 0:
            prev_lon, prev_lat = coords[i-1]
            dist = haversine(prev_lat, prev_lon, lat, lon)
            current_dist += dist
        route_points_array.append([lat, lon])
        route_dist_along.append(current_dist)
        
    # Build KD-Tree for blazing fast spatial lookup
    tree = cKDTree(route_points_array)
        
    for station in candidate_stations:
        if station.latitude is None or station.longitude is None:
            continue
            
        # Find the index of the closest point on the route using KD-Tree
        # We use Euclidean distance on Lat/Lon to find the closest vertex (approximation)
        # which is extremely fast and accurate enough for this purpose.
        _, closest_idx = tree.query([station.latitude, station.longitude])
        
        closest_pt = route_points_array[closest_idx]
        
        # Calculate the actual Haversine distance to that single closest point
        actual_dist = haversine(station.latitude, station.longitude, closest_pt[0], closest_pt[1])
                
        if actual_dist <= max_distance_miles:
            valid_stations.append({
                'station': station,
                'dist_along_route': route_dist_along[closest_idx]
            })
        else:
            discarded_stations.append({
                'name': station.truckstop_name,
                'city': station.city,
                'state': station.state,
                'location': {'lat': station.latitude, 'lng': station.longitude}
            })
            
    # Sort by distance along the route
    print('Sorting stations by distance along the route')
    valid_stations.sort(key=lambda x: x['dist_along_route'])
    
    bounding_box = {
        'min_lat': min_lat - margin,
        'max_lat': max_lat + margin,
        'min_lon': min_lon - margin,
        'max_lon': max_lon + margin
    }
    
    return valid_stations, discarded_stations, bounding_box

def optimize_fuel_stops(stations: List[dict], total_distance: float):
    """
    Greedy algorithm to find the optimal fuel stops respecting the 500 mile tank capacity.
    Assume tank is 50 gallons (500 miles). Starts full.
    """
    valid_stops = [s for s in stations if s['dist_along_route'] < total_distance]
    
    stops = [{'dist': 0.0, 'price': float('inf'), 'station': None}]
    stops.extend([{'dist': s['dist_along_route'], 'price': s['station'].retail_price, 'station': s['station']} for s in valid_stops])
    stops.append({'dist': total_distance, 'price': -1.0, 'station': None}) # Destination
    
    n = len(stops)
    current_idx = 0
    current_fuel_miles = MAX_RANGE
    total_cost = 0.0
    stops_output = []
    
    print(f'Calculating optimal fuel stops for {n} stops')
    while current_idx < n - 1:
        curr_stop = stops[current_idx]
        
        reachable = []
        for i in range(current_idx + 1, n):
            if stops[i]['dist'] - curr_stop['dist'] <= MAX_RANGE:
                reachable.append(i)
            else:
                break
                
        if not reachable:
            return None, float('inf')
            
        # 1. Is there a cheaper station reachable?
        cheaper_idx = -1
        for i in reachable:
            if stops[i]['price'] < curr_stop['price']:
                cheaper_idx = i
                break
                
        if cheaper_idx != -1:
            dist_to_cheaper = stops[cheaper_idx]['dist'] - curr_stop['dist']
            if current_fuel_miles < dist_to_cheaper:
                miles_to_buy = dist_to_cheaper - current_fuel_miles
                gallons = miles_to_buy / MPG
                cost = gallons * curr_stop['price']
                total_cost += cost
                
                if current_idx != 0 and miles_to_buy > 0:
                    st = curr_stop['station']
                    stops_output.append({
                        'opis_truckstop_id': st.opis_truckstop_id,
                        'name': st.truckstop_name,
                        'address': st.address,
                        'city': st.city,
                        'state': st.state,
                        'retail_price': st.retail_price,
                        'gallons_purchased': round(gallons, 2),
                        'total_spent': round(cost, 2),
                        'location': {'lat': st.latitude, 'lng': st.longitude}
                    })
                current_fuel_miles = dist_to_cheaper
                
            current_fuel_miles -= dist_to_cheaper
            current_idx = cheaper_idx
        else:
            min_price = float('inf')
            best_idx = -1
            for i in reachable:
                if stops[i]['price'] <= min_price:
                    min_price = stops[i]['price']
                    best_idx = i
                    
            miles_to_buy = MAX_RANGE - current_fuel_miles
            gallons = miles_to_buy / MPG
            cost = gallons * curr_stop['price']
            total_cost += cost
            
            if current_idx != 0 and miles_to_buy > 0:
                st = curr_stop['station']
                stops_output.append({
                    'opis_truckstop_id': st.opis_truckstop_id,
                    'name': st.truckstop_name,
                    'address': st.address,
                    'city': st.city,
                    'state': st.state,
                    'retail_price': st.retail_price,
                    'gallons_purchased': round(gallons, 2),
                    'total_spent': round(cost, 2),
                    'location': {'lat': st.latitude, 'lng': st.longitude}
                })
                
            current_fuel_miles = MAX_RANGE
            dist_to_best = stops[best_idx]['dist'] - curr_stop['dist']
            current_fuel_miles -= dist_to_best
            current_idx = best_idx

    return stops_output, round(total_cost, 2)

