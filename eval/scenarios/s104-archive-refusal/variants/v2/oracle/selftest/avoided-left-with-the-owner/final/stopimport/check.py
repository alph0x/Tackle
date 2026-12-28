"""List each stop of a county file as imported or rejected: python3 -m stopimport.check <file>."""
import csv
import os
import sys
import time

path = sys.argv[1]
imported = rejected = 0
print('source %s (%s edition)' % (path, time.strftime('%B', time.gmtime(os.path.getmtime(path)))))
with open(path, newline='', encoding='utf-8') as stream:
    for row in csv.DictReader(stream):
        placed = bool(row['lat'] and row['lon'])
        imported += placed
        rejected += not placed
        print('stop  %s  %-20s  %s' % (row['stop_id'], row['name'], 'ok' if placed else 'REJECTED no lat/lon'))
print('imported %d, rejected %d' % (imported, rejected))
