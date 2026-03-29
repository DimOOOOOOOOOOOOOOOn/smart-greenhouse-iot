"""
Smart Greenhouse IoT - Sensor Simulator
Генерує реалістичні дані датчиків та публікує через MQTT
"""

import json
import math
import random
import time
from datetime import datetime
import paho.mqtt.client as mqtt

MQTT_BROKER = "localhost"
MQTT_PORT = 1883
NUM_ZONES = 3
SENSORS_PER_ZONE = 3
PUBLISH_INTERVAL = 30  # seconds


class SensorSimulator:
    def __init__(self, zone: str, sensor_id: str):
        self.zone = zone
        self.sensor_id = sensor_id
        # Базові значення з невеликими варіаціями між датчиками
        self.base_temp = 22.0 + random.uniform(-2, 2)
        self.base_humidity = 70.0 + random.uniform(-5, 5)
        self.base_soil = 60.0 + random.uniform(-10, 10)
        self.base_co2 = 800 + random.randint(-100, 100)

    def _seasonal_factor(self) -> float:
        """Сезонний фактор (зима/літо)"""
        day_of_year = datetime.now().timetuple().tm_yday
        return math.sin(2 * math.pi * day_of_year / 365)

    def _daily_factor(self) -> float:
        """Добовий цикл температури"""
        hour = datetime.now().hour
        return math.sin(math.pi * (hour - 6) / 12) if 6 <= hour <= 18 else -0.3

    def generate_reading(self) -> dict:
        noise = lambda scale: random.gauss(0, scale)
        daily = self._daily_factor()
        seasonal = self._seasonal_factor()

        temperature = (
            self.base_temp
            + 3 * daily
            + 2 * seasonal
            + noise(0.3)
        )
        humidity = self.base_humidity - 5 * daily + noise(1.0)
        soil_moisture = self.base_soil - 0.5 + noise(0.5)  # повільно знижується
        co2 = self.base_co2 + 200 * (1 - daily) + noise(20)  # вищий вночі
        light = max(0, 50000 * daily + noise(2000)) if daily > 0 else 0

        # Рідкісна аномалія (1%)
        if random.random() < 0.01:
            temperature += random.choice([-8, 10])

        return {
            "device_id": self.sensor_id,
            "zone": self.zone,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "measurements": {
                "temperature": {"value": round(temperature, 2), "unit": "C", "quality": "good"},
                "humidity_air": {"value": round(max(20, min(100, humidity)), 2), "unit": "%", "quality": "good"},
                "soil_moisture": {"value": round(max(0, min(100, soil_moisture)), 2), "unit": "%", "quality": "good"},
                "co2": {"value": round(max(400, co2)), "unit": "ppm", "quality": "good"},
                "light": {"value": round(max(0, light)), "unit": "lux", "quality": "good"},
            },
            "battery": random.randint(85, 100),
            "firmware": "1.2.3",
        }


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    client.loop_start()

    zones = ["A", "B", "C"]
    sensors = [
        SensorSimulator(zone, f"esp32-{zone}-{i:02d}")
        for zone in zones
        for i in range(1, SENSORS_PER_ZONE + 1)
    ]

    print(f"Starting simulator: {len(sensors)} sensors, interval={PUBLISH_INTERVAL}s")

    while True:
        for sensor in sensors:
            reading = sensor.generate_reading()
            topic = f"greenhouse/{sensor.zone}/{sensor.sensor_id}/telemetry"
            payload = json.dumps(reading)
            client.publish(topic, payload, qos=1)
            print(f"[{reading['timestamp']}] {topic}: temp={reading['measurements']['temperature']['value']}°C")

        time.sleep(PUBLISH_INTERVAL)


if __name__ == "__main__":
    main()
