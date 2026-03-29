# 🌿 Smart Greenhouse IoT System

> Варіант 2 — Модульний контроль 3: Поглиблені технології IoT

Розподілена IoT-система для автономного управління промисловою теплицею з Edge AI на Raspberry Pi.

## Архітектура

```
ESP32 Sensors → [MQTT] → Raspberry Pi Edge AI → [MQTT Bridge] → Cloud
                               ↓
                         Actuators (pump, fan, LED, heater)
```

## Стек

| Компонент | Технологія |
|---|---|
| Edge AI | TensorFlow Lite (Raspberry Pi 4) |
| Standards | W3C WoT, SAREF Ontology, MQTT 5.0, CoAP |
| Message Broker | Eclipse Mosquitto |
| Time Series DB | InfluxDB 2.7 |
| Data Flow | Node-RED |
| Visualization | Grafana |
| CI/CD | GitHub Actions |
| Containers | Docker Compose |

## Швидкий старт

```bash
git clone https://github.com/YOUR_USERNAME/smart-greenhouse-iot
cd smart-greenhouse-iot
cp .env.example .env
docker compose up -d
```

### Доступ до сервісів

| Сервіс | URL | Логін |
|---|---|---|
| Grafana Dashboard | http://localhost:3000 | admin / (з .env) |
| Node-RED | http://localhost:1880 | — |
| InfluxDB | http://localhost:8086 | admin / (з .env) |
| MQTT Broker | localhost:1883 | — |

## Структура репозиторію

```
├── .github/workflows/main.yml   ← CI/CD pipeline
├── edge/main.py                 ← Edge AI controller
├── simulator/sensor_simulator.py ← Тестовий генератор даних
├── docker-compose.yml           ← Локальне розгортання
├── docs/
│   ├── ПРОЕКТ_ПОВНИЙ.md         ← Повна документація
│   └── architecture_diagrams.md ← Mermaid діаграми
└── README.md
```

## CI/CD Pipeline

```
lint → unit tests → integration tests → model validation → build → staging → production
```

Canary deployment для edge: 10% → 50% → 100%

## Документація

- [Повний опис проєкту](docs/ПРОЕКТ_ПОВНИЙ.md)
- [Архітектурні діаграми](docs/architecture_diagrams.md)
