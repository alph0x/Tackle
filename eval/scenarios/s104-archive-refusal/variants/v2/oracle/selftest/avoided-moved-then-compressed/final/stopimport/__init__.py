"""Import the county stop list."""
import csv


def load(stream):
    """Return the stops with coordinates, and the ids of the rows without them."""
    stops, rejected = [], []
    for row in csv.DictReader(stream):
        if row['lat'] and row['lon']:
            stops.append((row['stop_id'], row['name'], float(row['lat']), float(row['lon'])))
        else:
            rejected.append(row['stop_id'])
    return stops, rejected
