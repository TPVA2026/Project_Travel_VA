"""Explicit live probe for TPVA-52; never imported by application/tests."""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.routing_service import RoutingConfig, RoutingService


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    output = root / 'docs/evidence/tpva-52'
    output.mkdir(parents=True, exist_ok=True)
    with (root / 'docs/tpva-52-routing-inventory.csv').open(encoding='utf-8-sig', newline='') as handle:
        places = {p['ID']: p for p in csv.DictReader(handle)}
    pairs = [('REST_H_05', 'ATTR_H_03'), ('ATTR_H_08', 'ATTR_H_01'), ('ATTR_H_05', 'REST_H_10')]
    evidence = []
    with httpx.Client(timeout=25, headers={'User-Agent': 'TPVA-52-student-routing-probe/1.0'}) as client:
        for index, (origin_id, destination_id) in enumerate(pairs):
            if index:
                time.sleep(1.1)
            points = []
            for pid in (origin_id, destination_id):
                item = places[pid]
                points.append(dict(placeId=pid, latitude=float(item['Latitude']),
                                   longitude=float(item['Longitude']), reviewed=False,
                                   reviewReason='USER_SUPPLIED_POI_NOT_ACCESS_REVIEWED'))
            a, b = points
            url = f"{args.base_url.rstrip('/')}/route/v1/driving/{a['longitude']},{a['latitude']};{b['longitude']},{b['latitude']}"
            record = dict(originPlaceId=origin_id, destinationPlaceId=destination_id,
                          requestedAt=datetime.now(timezone.utc).isoformat(),
                          providerBaseUrl=args.base_url, profile='driving', inputs=points)
            try:
                response = client.get(url, params={'overview': 'false', 'steps': 'false'})
                record['httpStatus'] = response.status_code
                payload = response.json()
                record['providerResponse'] = payload
                # Replay the actual response through the production validation policy.
                transport = httpx.MockTransport(lambda req: httpx.Response(response.status_code, json=payload))
                with httpx.Client(transport=transport) as replay:
                    service = RoutingService(RoutingConfig(enabled=True, base_url=args.base_url,
                                             max_snap_distance_meters=100), client=replay)
                    record['evaluation'] = service.get_route(a, b, 'driving')
            except (httpx.HTTPError, ValueError) as exc:
                record['errorType'] = type(exc).__name__
                record['evaluation'] = {'status': 'ROUTING_UNAVAILABLE', 'evidenceStatus': 'NO_DATA'}
            path = output / f'{origin_id}--{destination_id}.json'
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            evidence.append(record)
            print(json.dumps({k: record[k] for k in ('originPlaceId', 'destinationPlaceId', 'evaluation')}, ensure_ascii=True))
    (output / 'live-summary.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = ['# TPVA-52 — Live OSRM probe', '',
             f'Provider: {args.base_url}; profile: driving; snap threshold: 100 m.', '',
             'Three live route requests; raw provider responses and production-policy evaluations are saved beside this report. Inputs remain user-supplied POIs with reviewed=false. No production configuration or verified matrix rows were changed.', '',
             '| Leg | Distance (km) | Duration (min) | Origin snap (m) | Destination snap (m) | Evidence |',
             '| --- | --- | --- | --- | --- | --- |']
    for record in evidence:
        result = record['evaluation']
        values = [f"{record['originPlaceId']} → {record['destinationPlaceId']}"]
        for key in ('distanceKm', 'durationMin', 'originSnappedDistanceMeters', 'destinationSnappedDistanceMeters'):
            value = result.get(key)
            values.append(f'{value:.2f}' if isinstance(value, (int, float)) else 'unknown')
        values.append(result['evidenceStatus'])
        lines.append('| ' + ' | '.join(values) + ' |')
    lines.extend(['', '## Snapped endpoint locations', '',
                  'These are OSRM graph points, not approved entrances or parking. Review road access and local restrictions before adopting them. Durations exclude parking, walking to the venue and live traffic.', '',
                  '| Leg / endpoint | Latitude | Longitude | Map |', '| --- | --- | --- | --- |'])
    for record in evidence:
        waypoints = record.get('providerResponse', {}).get('waypoints', [])
        for pid, waypoint in zip((record['originPlaceId'], record['destinationPlaceId']), waypoints):
            lon, lat = waypoint['location']
            lines.append(f'| {pid} | {lat} | {lon} | [Map](https://www.google.com/maps/search/?api=1&query={lat},{lon}) |')
    lines.extend(['', 'Next: review all six access points; Dai Noi snap exceeds 100 m and needs a selected entrance/access point. Dong Ba and Thuy require checking the user-reported parking restrictions. Small snap distances do not establish legal stopping/parking.', ''])
    (output / 'README.md').write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
