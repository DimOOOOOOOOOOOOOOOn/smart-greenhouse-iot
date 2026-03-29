import json, logging, os, random, socket, struct, time, urllib.request
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MQTT_BROKER = os.environ.get("MQTT_BROKER", "mosquitto")
MQTT_PORT = int(os.environ.get("MQTT_PORT", 1883))
INFLUX_URL = os.environ.get("INFLUX_URL", "http://influxdb:8086")
INFLUX_TOKEN = os.environ.get("INFLUX_TOKEN", "mytoken123")
INFLUX_ORG = os.environ.get("INFLUX_ORG", "greenhouse-org")
INFLUX_BUCKET = os.environ.get("INFLUX_BUCKET", "sensors")

def write_influx(line):
    url = f"{INFLUX_URL}/api/v2/write?org={INFLUX_ORG}&bucket={INFLUX_BUCKET}&precision=s"
    req = urllib.request.Request(url, data=line.encode(), method="POST")
    req.add_header("Authorization", f"Token {INFLUX_TOKEN}")
    req.add_header("Content-Type", "text/plain; charset=utf-8")
    try:
        urllib.request.urlopen(req, timeout=5)
        logger.info("Written to InfluxDB OK")
    except Exception as e:
        logger.error(f"InfluxDB error: {e}")

def mqtt_connect(broker, port, client_id):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect((broker, port))
    s.settimeout(2.0)
    cid = client_id.encode()
    remaining = 10 + 2 + len(cid)
    pkt = bytearray([0x10, remaining]) + b'\x00\x04MQTT\x04\x02\x00\x3C'
    pkt += struct.pack('!H', len(cid)) + cid
    s.sendall(bytes(pkt))
    s.recv(4)
    return s

def mqtt_subscribe(sock, topic):
    tb = topic.encode()
    mid = random.randint(1, 65535)
    pkt = bytearray([0x82, 2 + 2 + len(tb) + 1])
    pkt += struct.pack('!H', mid) + struct.pack('!H', len(tb)) + tb + b'\x00'
    sock.sendall(bytes(pkt))

def process(payload):
    try:
        r = json.loads(payload)
        m = r.get("measurements", {})
        temp  = m.get("temperature",  {}).get("value", 0)
        hum   = m.get("humidity_air", {}).get("value", 0)
        soil  = m.get("soil_moisture",{}).get("value", 0)
        co2   = m.get("co2",          {}).get("value", 0)
        light = m.get("light",        {}).get("value", 0)
        zone  = r.get("zone", "A")
        sid   = r.get("device_id", "unknown")
        line  = (f"greenhouse_sensors,zone={zone},sensor_id={sid} "
                 f"temperature={temp},humidity={hum},soil_moisture={soil},"
                 f"co2={co2},light={light}")
        logger.info(f"[{sid}] temp={temp} hum={hum} soil={soil} co2={co2}")
        write_influx(line)
    except Exception as e:
        logger.error(f"Process error: {e}")

def main():
    logger.info(f"Connecting to {MQTT_BROKER}:{MQTT_PORT}...")
    sock = None
    for attempt in range(10):
        try:
            sock = mqtt_connect(MQTT_BROKER, MQTT_PORT, "edge-ai")
            logger.info("Connected to MQTT!")
            break
        except Exception as e:
            logger.warning(f"Attempt {attempt+1}/10: {e}")
            time.sleep(5)
    else:
        logger.error("Cannot connect. Exiting.")
        return

    mqtt_subscribe(sock, "greenhouse/#")
    logger.info("Listening for sensor data...")

    buffer = b""
    while True:
        try:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buffer += chunk
            while len(buffer) >= 2:
                ptype = (buffer[0] & 0xF0) >> 4
                if ptype != 3:
                    buffer = buffer[1:]
                    continue
                idx = 1
                remaining = 0
                multiplier = 1
                while idx < len(buffer):
                    b = buffer[idx]; idx += 1
                    remaining += (b & 127) * multiplier
                    multiplier *= 128
                    if not (b & 128):
                        break
                if len(buffer) < idx + remaining:
                    break
                tlen = struct.unpack('!H', buffer[idx:idx+2])[0]
                payload_bytes = buffer[idx+2+tlen:idx+remaining]
                buffer = buffer[idx+remaining:]
                try:
                    payload = payload_bytes.decode('utf-8')
                    if payload.startswith('{'):
                        process(payload)
                except Exception:
                    pass
        except socket.timeout:
            continue
        except Exception as e:
            logger.error(f"Loop error: {e}")
            time.sleep(1)

if __name__ == "__main__":
    main()