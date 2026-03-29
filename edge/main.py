"""
Smart Greenhouse IoT - Edge AI Controller
Виконується на Raspberry Pi 4, управляє актуаторами
"""

import json
import logging
import numpy as np
from datetime import datetime
from collections import deque
import paho.mqtt.client as mqtt

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Спроба завантажити TFLite (може не бути на dev-машині)
try:
    import tflite_runtime.interpreter as tflite
    TFLITE_AVAILABLE = True
except ImportError:
    try:
        import tensorflow as tf
        TFLITE_AVAILABLE = True
    except ImportError:
        TFLITE_AVAILABLE = False
        logger.warning("TFLite not available — using rule-based fallback only")

ACTIONS = ["OPTIMAL", "HEAT", "COOL", "IRRIGATE", "ILLUMINATE", "VENTILATE", "MULTI_ACTION"]


class RuleBasedController:
    """Детерміністична fallback система"""

    THRESHOLDS = {
        "temp_min": 18.0,
        "temp_max": 28.0,
        "humidity_air_min": 60.0,
        "humidity_air_max": 85.0,
        "soil_moisture_min": 40.0,
        "co2_max": 1200,
        "light_min_daytime": 5000,
    }

    def decide(self, features: dict) -> str:
        actions = []

        if features["temperature"] < self.THRESHOLDS["temp_min"]:
            actions.append("HEAT")
        elif features["temperature"] > self.THRESHOLDS["temp_max"]:
            actions.append("COOL")

        if features["soil_moisture"] < self.THRESHOLDS["soil_moisture_min"]:
            actions.append("IRRIGATE")

        if features["co2"] > self.THRESHOLDS["co2_max"]:
            actions.append("VENTILATE")

        if self._is_daytime() and features["light"] < self.THRESHOLDS["light_min_daytime"]:
            actions.append("ILLUMINATE")

        if len(actions) == 0:
            return "OPTIMAL"
        if len(actions) == 1:
            return actions[0]
        return "MULTI_ACTION"

    def _is_daytime(self) -> bool:
        return 6 <= datetime.now().hour <= 20


class EdgeAnomalyDetector:
    """Sliding window Z-score аномалії"""

    def __init__(self, window_size=60, z_threshold=3.0):
        self.windows: dict[str, deque] = {}
        self.window_size = window_size
        self.z_threshold = z_threshold

    def check(self, parameter: str, value: float) -> dict:
        if parameter not in self.windows:
            self.windows[parameter] = deque(maxlen=self.window_size)
        window = self.windows[parameter]
        window.append(value)

        if len(window) < 10:
            return {"is_anomaly": False}

        mean = float(np.mean(window))
        std = float(np.std(window))
        if std < 1e-6:
            return {"is_anomaly": False}

        z_score = abs((value - mean) / std)
        return {
            "is_anomaly": z_score > self.z_threshold,
            "z_score": round(z_score, 2),
            "mean": round(mean, 2),
            "severity": "critical" if z_score > 5 else "warning",
        }


class EdgeAIController:
    """Головний контролер edge-рівня"""

    def __init__(self, model_path: str = "models/greenhouse_model.tflite"):
        self.rule_engine = RuleBasedController()
        self.anomaly_detector = EdgeAnomalyDetector()
        self.model_available = False

        if TFLITE_AVAILABLE:
            try:
                self._load_model(model_path)
                logger.info("TFLite model loaded successfully")
            except Exception as e:
                logger.warning(f"Failed to load model: {e} — using rule-based fallback")

    def _load_model(self, path: str):
        try:
            import tflite_runtime.interpreter as tflite
            self.interpreter = tflite.Interpreter(model_path=path)
        except ImportError:
            import tensorflow as tf
            self.interpreter = tf.lite.Interpreter(model_path=path)
        self.interpreter.allocate_tensors()
        self.input_details = self.interpreter.get_input_details()
        self.output_details = self.interpreter.get_output_details()
        self.model_available = True

    def _extract_features(self, measurements: dict) -> list:
        now = datetime.now()
        return [
            measurements.get("temperature", {}).get("value", 22.0),
            measurements.get("humidity_air", {}).get("value", 70.0),
            measurements.get("soil_moisture", {}).get("value", 60.0),
            measurements.get("co2", {}).get("value", 800.0),
            measurements.get("light", {}).get("value", 10000.0),
            float(now.hour),
            float(now.weekday()),
            float((now.month % 12) // 3),  # season 0-3
        ]

    def process_reading(self, reading: dict) -> dict:
        measurements = reading.get("measurements", {})
        features_list = self._extract_features(measurements)
        features_dict = {
            "temperature": features_list[0],
            "soil_moisture": features_list[2],
            "co2": features_list[3],
            "light": features_list[4],
        }

        # Перевірка аномалій
        anomalies = {}
        for param, val in features_dict.items():
            result = self.anomaly_detector.check(param, val)
            if result["is_anomaly"]:
                anomalies[param] = result
                logger.warning(f"Anomaly detected: {param}={val}, z={result['z_score']}")

        # Прийняття рішення
        if self.model_available:
            action, confidence = self._ai_decision(features_list)
            method = "ai_model"
        else:
            action = self.rule_engine.decide(features_dict)
            confidence = 1.0
            method = "rule_based"

        decision = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "device_id": reading.get("device_id"),
            "zone": reading.get("zone"),
            "model_version": "2.1.0",
            "decision_method": method,
            "action": action,
            "confidence": round(confidence, 4),
            "anomalies_detected": anomalies,
            "executed": True,
            "operator_override": False,
        }

        logger.info(f"Decision [{method}]: {action} (confidence={confidence:.2f}) zone={reading.get('zone')}")
        return decision

    def _ai_decision(self, features: list) -> tuple:
        input_data = np.array([features], dtype=np.float32)
        self.interpreter.set_tensor(self.input_details[0]["index"], input_data)
        self.interpreter.invoke()
        output = self.interpreter.get_tensor(self.output_details[0]["index"])[0]
        best_idx = int(np.argmax(output))
        return ACTIONS[best_idx], float(output[best_idx])


def main():
    controller = EdgeAIController()
    decisions_log = []

    def on_message(client, userdata, msg):
        try:
            reading = json.loads(msg.payload.decode())
            decision = controller.process_reading(reading)
            decisions_log.append(decision)

            # Публікуємо рішення для актуаторів
            action_topic = f"greenhouse/{decision['zone']}/actuators/command"
            client.publish(action_topic, json.dumps(decision), qos=1)

            # Аудит-лог
            audit_topic = f"greenhouse/{decision['zone']}/audit/decisions"
            client.publish(audit_topic, json.dumps(decision), qos=1)

        except Exception as e:
            logger.error(f"Error processing message: {e}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_message = on_message
    client.connect("localhost", 1883, 60)
    client.subscribe("greenhouse/+/+/telemetry", qos=1)
    logger.info("Edge AI Controller started, listening for sensor data...")
    client.loop_forever()


if __name__ == "__main__":
    main()
