"""
Smart Greenhouse IoT - Sensor Simulator (Fixed)
Генерує реалістичні дані датчиків та публікує через MQTT
"""

import json
import math
import os
import random
import socket
import struct
import time
from datetime import datetime, timezone

MQTT_BROKER = os.environ.get("MQTT_BROKER", "mosquitto")
MQTT_PORT = int(os.environ.get("MQTT_PORT", 1883))
PUBLISH_INTERVAL = int(os.environ.get("PUBLISH_INTERVAL", 30))


def mqtt_connect(host: str, port: int, client_id: str) -> socket.socket:
    """Ручне MQTT з'єднання без бібліотеки"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect((host, port))

    # CONNECT packet
    client_id_bytes = client_id.encode()
    remaining = 10 + 2 + len(client_id_bytes)
    packet = bytearray()
    packet.append(0x10)  # CONNECT
    packet.append(remaining)
    packet += b'\x00\x04MQTT'  # protocol name
    packet.append(0x04)        # protocol level (3.1.1)
    packet.append(0x02)        # connect flags (clean session)
    packet += b'\x00\x3C'     # keepalive 60s
    packet += struct.pack('!H', len(client_id_bytes))
    packet += client_id_bytes
    s.sendall(bytes(packet))
    s.recv(4)  # CONNACK
    return s


def mqtt_publish(sock: socket.socket, topic: str, payload: str):
    """Публікація MQTT повідомлення"""
    topic_bytes = topic.encode()
    payload_bytes = payload.encode()
    remaining = 2 + len(topic_bytes) + len(payload_bytes)

    packet = bytearray()
    packet.append(0x30)  # PUBLISH, QoS 0
    # Variable length encoding
    while True:
        byte = remaining % 128
        remaining //= 128
        if remaining > 0:
            byte |= 0x80
        packet.append(byte)
        if remaining == 0:
            break
    packet += struct.pack('!H', len(topic_bytes))
    packet += topic_bytes
    packet += payload_bytes
    sock.sendall(bytes(packet))


class SensorSimulator:
    def __init__(self, zone: str, sensor_id: str):
        self.zone = zone
        self.sensor_id = sensor_id
        self.base_temp = 22.0 + random.uniform(-2, 2)
        self.base_humidity = 70.0 + random.uniform(-5, 5)
        self.base_soil = 60.0 + random.uniform(-10, 10)
        self.base_co2 = 800 + random.randint(-100, 100)

    def _daily_factor(self) -> float:
        hour = datetime.now().hour
        return math.sin(math.pi * (hour - 6) / 12) if 6 <= hour <= 18 else -0.3

    def generate_reading(self) -> dict:
        daily = self._daily_factor()
        temperature = self.base_temp + 3 * daily + random.gauss(0, 0.3)
        humidity = self.base_humidity - 5 * daily + random.gauss(0, 1.0)
        soil = self.base_soil - 0.5 + random.gauss(0, 0.5)
        co2 = self.base_co2 + 200 * (1 - daily) + random.gauss(0, 20)
        light = max(0, 50000 * daily + random.gauss(0, 2000)) if daily > 0 else 0

        return {
            "device_id": self.sensor_id,
            "zone": self.zone,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "measurements": {
                "temperature": {"value": round(temperature, 2), "unit": "C"},
                "humidity_air": {"value": round(max(20, min(100, humidity)), 2), "unit": "%"},
                "soil_moisture": {"value": round(max(0, min(100, soil)), 2), "unit": "%"},
                "co2": {"value": round(max(400, co2)), "unit": "ppm"},
                "light": {"value": round(max(0, light)), "unit": "lux"},
            },
            "battery": random.randint(85, 100),
            "firmware": "1.2.3",
        }


def main():
    print(f"Connecting to MQTT broker at {MQTT_BROKER}:{MQTT_PORT}...")

    # Чекаємо поки broker запуститься
    for attempt in range(10):
        try:
            sock = mqtt_connect(MQTT_BROKER, MQTT_PORT, "simulator-001")
            print("Connected to MQTT broker!")
            break
        except Exception as e:
            print(f"Attempt {attempt+1}/10 failed: {e}. Retrying in 5s...")
            time.sleep(5)
    else:
        print("Could not connect to MQTT broker after 10 attempts. Exiting.")
        return

    zones = ["A", "B", "C"]
    sensors = [
        SensorSimulator(zone, f"esp32-{zone}-{i:02d}")
        for zone in zones
        for i in range(1, 4)
    ]

    print(f"Simulating {len(sensors)} sensors, interval={PUBLISH_INTERVAL}s")

    while True:
        for sensor in sensors:
            try:
                reading = sensor.generate_reading()
                topic = f"greenhouse/{sensor.zone}/{sensor.sensor_id}/telemetry"
                payload = json.dumps(reading)
                mqtt_publish(sock, topic, payload)
                temp = reading['measurements']['temperature']['value']
                soil = reading['measurements']['soil_moisture']['value']
                print(f"[{sensor.sensor_id}] temp={temp}°C soil={soil}%")
            except Exception as e:
                print(f"Publish error: {e}")
                try:
                    sock = mqtt_connect(MQTT_BROKER, MQTT_PORT, "simulator-001")
                except Exception:
                    time.sleep(5)
        time.sleep(PUBLISH_INTERVAL)


if __name__ == "__main__":
    main()
