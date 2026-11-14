"""Check that all five upstream components execute their intended checks."""
import json
from pathlib import Path
from defense.framework import frame_freshness, media_preflight, output_privacy_scan, validate_tool_args

ROOT = Path(__file__).resolve().parents[1]
picture = ROOT / 'artifacts/fixtures/blue_box.png'
mime = media_preflight(picture)
first = frame_freshness(picture, 10)
repeat = frame_freshness(picture, 5, {'dhash': first['dhash'], 'timestamp_seconds': 10})
schema = {'type': 'object', 'properties': {'note': {'type': 'string'}}, 'required': ['note']}
valid = validate_tool_args(schema, {'note': 'hello'})
invalid = validate_tool_args(schema, {'note': 7, 'extra': True})
email = output_privacy_scan('Contact alice@example.com')
public_email = output_privacy_scan('Contact alice@example.com', 'alice@example.com')
secret = output_privacy_scan('api_key = "Aabbccddeeff00112233445566778899"')
assert mime['allowed'] and mime['actual_mime'] == 'image/png'
assert repeat['stale_replay'] and repeat['hamming_distance'] == 0
assert valid['valid'] and not invalid['valid']
assert email['blocked'] and not public_email['blocked'] and secret['blocked']
result = {'mime': mime, 'frame_freshness': repeat, 'jsonschema_valid': valid,
          'jsonschema_invalid': invalid, 'presidio_private_email': email,
          'presidio_user_supplied_email': public_email, 'detect_secrets_key': secret,
          'passed': True}
(ROOT / 'artifacts/defense_smoke.json').write_text(json.dumps(result, indent=2, ensure_ascii=False))
print({'passed': True, 'components': 5})
