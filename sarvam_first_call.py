"""First call to Sarvam's chat API. Needs `pip install sarvamai` and SARVAM_API_KEY in the environment or .env."""
import os
from pathlib import Path

from sarvamai import SarvamAI

env = Path(__file__).with_name(".env")
if "SARVAM_API_KEY" not in os.environ and env.exists():
    os.environ.update(l.split("=", 1) for l in env.read_text().splitlines() if "=" in l and not l.startswith("#"))

client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
reply = client.chat.completions_v2(
    model="sarvam-105b",
    messages=[{"role": "user", "content": "पहली बार PM SVANidhi लोन में ज़्यादा से ज़्यादा कितने रुपये मिल सकते हैं?"}],
)
print(reply.choices[0].message.content)
print(reply.usage)
