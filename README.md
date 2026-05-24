# Fuel Optimization API

This is a Django-based REST API designed to calculate the most cost-effective fueling strategy for a vehicle traveling across the US, assuming a 50-gallon tank capacity (500 miles range).

## Setup Instructions

The database (`db.sqlite3`) is already populated with the gas station coordinates (geocoded from the provided CSV). **You do not need to run any data ingestion scripts.**

1. **Create and activate a virtual environment** (optional but recommended):
   ```bash
   python -m venv env
   # On Windows:
   .\env\Scripts\activate
   # On Mac/Linux:
   source env/bin/activate
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the development server**:
   ```bash
   python manage.py runserver
   ```

## Usage and Parameters

The API exposes a single main endpoint: `/api/route/`

It accepts the following GET parameters:
*   `start`: The starting location (e.g., "Los Angeles, CA" or a full address).
*   `finish`: The destination location (e.g., "Dallas, TX" or a full address).
*   `viewMap`: (Optional) Boolean (`true` or `false`). 
    *   If omitted or `false`, the API returns a pure JSON payload with the route geometry, total cost, and optimal stops.
    *   If `true`, the API returns a visual UI map built with Leaflet and Tailwind CSS, where you can see the route, the optimal fuel stops (blue pins), the discarded stations (gray circles), and the geographical bounding box used for filtering.

## Example Routes

You can test the API by clicking on the following example routes (assuming the server is running on localhost:8000):

1. **Cross-Country Route (LA to Dallas)**
   [http://localhost:8000/api/route/?start=Los+Angeles,CA&finish=Dallas,TX&viewMap=true](http://localhost:8000/api/route/?start=Los+Angeles,CA&finish=Dallas,TX&viewMap=true)

2. **Full Address Routing (Providence to Mt Dora)**
   [http://localhost:8000/api/route/?start=32%20Branch%20Ave,%20Providence,%20RI%2002904,%20Estados%20Unidos&finish=3300%20FL-46,%20Mt%20Dora,%20FL%2032757,%20Estados%20Unidos&viewMap=true](http://localhost:8000/api/route/?start=32%20Branch%20Ave,%20Providence,%20RI%2002904,%20Estados%20Unidos&finish=3300%20FL-46,%20Mt%20Dora,%20FL%2032757,%20Estados%20Unidos&viewMap=true)

3. **City to Zip Code Routing (Las Vegas to Clanton)**
   [http://localhost:8000/api/route/?viewMap=true&start=Las+Vegas&finish=672%2C+Clanton%2C+AL+35045](http://localhost:8000/api/route/?viewMap=true&start=Las+Vegas&finish=672%2C+Clanton%2C+AL+35045)

*(Note: If you access `/api/route/?viewMap=true` without providing `start` and `finish`, it will render an interactive web form for you to input the locations manually).*

## Architecture Highlights
* **Routing**: Uses the open-source OSRM routing engine.
* **Spatial Optimization**: Implements `scipy.spatial.cKDTree` for `O(log N)` spatial lookups to rapidly match thousands of route coordinates to nearby candidate gas stations.
* **Greedy Algorithm**: Solves the Gas Station Problem utilizing a greedy approach that strictly respects the 500-mile tank constraint, buying optimal amounts of fuel only when economically viable.
