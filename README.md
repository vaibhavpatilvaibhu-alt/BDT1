# TransitPulse – Public Transportation Analytics Dashboard

A Flask-based mini-project demonstrating transportation data analysis with a local Python MapReduce-style pipeline, SQLite storage, interactive charts, and an OpenStreetMap/Leaflet map.

## Important data note
The included `dataset/sample_transport_data.csv` is **synthetic demonstration data**, not official BMTC data. The map coordinates are illustrative sample stop locations in Bengaluru and must not be represented as official bus routes or stop coordinates. Upload a verified dataset if you need official analysis.

## Run locally
1. Install Python 3.10 or newer.
2. Create and activate a virtual environment.
3. Run `pip install -r requirements.txt`.
4. Run `python app.py`.
5. Open `http://127.0.0.1:5000`.

Demo administrator:
- Email: `admin@transitpulse.local`
- Password: `ChangeMe123!`

Change the demo password and `SECRET_KEY` before any real deployment. This starter project creates the admin account automatically on first launch.

## CSV format
Required columns:
`route_id, route_name, stop_name, travel_date, travel_hour, passenger_count`

Optional columns:
`latitude, longitude, trip_count`

A sample CSV is included. Upload it from **Datasets** after signing in. Upload limit: 10 MB.

## MapReduce implementation
- `mapper.py` emits route, stop, hour and trip key-value pairs.
- `mapreduce_engine.py` groups/sorts intermediate pairs.
- `reducer.py` aggregates values.
This is a **local MapReduce simulation**, not a distributed Hadoop cluster. It is suitable for explaining Mapper, Shuffle & Sort, and Reducer in a mini-project. For a true Hadoop deployment, replace the local engine with Hadoop Streaming or PySpark on a configured cluster.

## Map
The map uses Leaflet and OpenStreetMap tiles. Internet access is required for map tiles. Only uploaded records with valid latitude/longitude appear. Verify coordinates before interpreting them.

## Deployment notes
Render's local filesystem may be ephemeral. For production, configure persistent disk or managed PostgreSQL and persistent object storage for uploaded datasets. The included SQLite setup is intended for local demonstration. Set `SECRET_KEY` as an environment variable.
