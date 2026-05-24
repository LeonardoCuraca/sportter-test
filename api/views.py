import json
from django.http import JsonResponse
from django.views import View
from geopy.geocoders import Nominatim
from api.services import get_route, get_stations_along_route, optimize_fuel_stops

class RouteOptimizationView(View):
    def get(self, request, *args, **kwargs):
        start = request.GET.get('start')
        finish = request.GET.get('finish')
        view_map = request.GET.get('viewMap', 'false').lower() == 'true'

        if (not start or not finish) and view_map:
            from django.shortcuts import render
            return render(request, 'api/map.html', {
                'route_geometry': 'null',
                'fuel_stops_json': '[]',
                'discarded_stations_json': '[]',
                'bounding_box_json': 'null',
                'show_form': True,
                'start': start or '',
                'finish': finish or ''
            })

        if not start or not finish:
            return JsonResponse({'error': 'Please provide both start and finish parameters'}, status=400)
            
        geolocator = Nominatim(user_agent="fuel_optimization_api")
        
        try:
            start_geo = geolocator.geocode(start, country_codes='US')
            finish_geo = geolocator.geocode(finish, country_codes='US')
            
            if not start_geo:
                return JsonResponse({'error': f'Could not geocode start location: {start}'}, status=400)
            if not finish_geo:
                return JsonResponse({'error': f'Could not geocode finish location: {finish}'}, status=400)
                
            start_coords = (start_geo.latitude, start_geo.longitude)
            end_coords = (finish_geo.latitude, finish_geo.longitude)

            print(f'Geocoded start and finish locations: {start_coords}, {end_coords}')
            
            # 1. Get Route
            print(f'Getting route from {start_coords} to {end_coords}')
            geometry, total_distance = get_route(start_coords, end_coords)

            print(f'Total distance: {total_distance}')
            
            # 2. Get Stations
            stations, discarded_stations, bounding_box = get_stations_along_route(geometry, max_distance_miles=2.0)

            # 3. Optimize Fuel
            print('Optimizing fuel stops')
            optimal_stops, total_cost = optimize_fuel_stops(stations, total_distance)
            
            if optimal_stops is None:
                return JsonResponse({
                    'error': 'Cannot complete route, stations are too far apart for the 500 mile range.'
                }, status=400)
                
            view_map = request.GET.get('viewMap', 'false').lower() == 'true'
            
            print(f'view_map: {view_map}')
            if view_map:
                from django.shortcuts import render
                context = {
                    'route_geometry': json.dumps(geometry),
                    'fuel_stops_json': json.dumps(optimal_stops),
                    'discarded_stations_json': json.dumps(discarded_stations),
                    'bounding_box_json': json.dumps(bounding_box),
                    'total_distance_miles': round(total_distance, 2),
                    'total_fuel_cost': total_cost,
                    'fuel_stops': optimal_stops,
                    'start': start,
                    'finish': finish
                }
                return render(request, 'api/map.html', context)
                
            return JsonResponse({
                'route_geometry': geometry,
                'total_distance_miles': round(total_distance, 2),
                'total_fuel_cost': total_cost,
                'fuel_stops': optimal_stops
            })
            
        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)
