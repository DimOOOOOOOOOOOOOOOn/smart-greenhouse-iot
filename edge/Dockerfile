FROM python:3.11-slim
WORKDIR /app
RUN pip install paho-mqtt numpy
COPY main.py .
ENV MQTT_BROKER=mosquitto
ENV MODEL_PATH=/models/greenhouse_model.tflite
ENV ENABLE_FALLBACK=true
CMD ["python", "main.py"]
