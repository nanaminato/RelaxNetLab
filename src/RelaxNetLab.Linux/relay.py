"""Linux controller probes originate on the gateway itself."""
import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lan
import packet

profile,case=sys.argv[1:3]
if profile=="probe":
    lan.CLIENT=lan.ENTRY
if case=="N90":
    packet.run_packet(profile,json.loads(sys.argv[3]),lan.main)
else:
    asyncio.run(lan.main(profile,case))
