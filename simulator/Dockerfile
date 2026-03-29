FROM python:3.11-slim
WORKDIR /app
RUN pip install paho-mqtt numpy
COPY sensor_simulator.py .
ENV MQTT_BROKER=mosquitto
ENV MQTT_PORT=1883
ENV PUBLISH_INTERVAL=30
CMD ["python", "sensor_simulator.py"]
