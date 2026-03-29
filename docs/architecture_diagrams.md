# Архітектурні діаграми — Smart Greenhouse IoT

## Діаграма 1: Загальна архітектура системи

```mermaid
graph TB
    subgraph SENSORS["🌡️ Sensor Layer (ESP32)"]
        S1[Датчик темп/вол\nDHT22]
        S2[Датчик CO2\nMH-Z19B]
        S3[Датчик освітл.\nBH1750]
        S4[pH ґрунту\npH-4502C]
        S5[Вологість ґрунту\nCapacitive]
    end

    subgraph EDGE["⚡ Edge Layer (Raspberry Pi 4)"]
        EB[Local MQTT\nBroker]
        WOT[WoT Servient\nThing Descriptions]
        AI[Edge AI Model\nTFLite inference]
        RE[Rule Engine\nFallback logic]
        ANOM[Anomaly\nDetector]
        LDB[(Local InfluxDB\n30-day cache)]
    end

    subgraph ACTUATORS["🔧 Actuators (ESP32)"]
        A1[💧 Насос поливу]
        A2[💨 Вентилятор]
        A3[💡 LED підсвітка]
        A4[🔥 Обігрівач]
        A5[🪟 Жалюзі]
    end

    subgraph CLOUD["☁️ Cloud Layer"]
        MB[MQTT Broker\nMosquitto]
        NR[Node-RED\nData Processing]
        IDB[(InfluxDB Cloud\n1-year retention)]
        PG[(PostgreSQL\nAggregated data)]
        GF[Grafana\nDashboard]
        API[REST API\nNode.js]
    end

    S1 & S2 & S3 & S4 & S5 -->|MQTT pub| EB
    EB --> WOT
    WOT --> AI
    AI --> RE
    AI --> ANOM
    AI -->|CoAP commands| A1 & A2 & A3 & A4 & A5
    EB --> LDB
    EB -->|MQTT bridge| MB
    MB --> NR
    NR --> IDB
    NR --> PG
    IDB --> GF
    PG --> GF
    API --> GF
```

## Діаграма 2: Data Pipeline

```mermaid
flowchart LR
    subgraph INGEST["Ingestion"]
        ESP[ESP32\nSensors]
        MQTT[MQTT Broker\nPort 1883]
    end

    subgraph PROCESS["Processing (Node-RED)"]
        PARSE[JSON Parser\n& Validator]
        AGG[Aggregator\navg/min/max]
        ANOM[Anomaly\nDetector]
        ALERT[Alert\nGenerator]
    end

    subgraph STORE["Storage"]
        IDB[(InfluxDB\nRaw time-series)]
        PG[(PostgreSQL\nAggregated)]
        BLOB[(Blob Storage\nModel artifacts)]
    end

    subgraph VISUALIZE["Visualization"]
        GRAF[Grafana\nDashboard]
        MOB[Mobile\nApp]
    end

    ESP -->|JSON payload| MQTT
    MQTT --> PARSE
    PARSE --> AGG
    PARSE --> ANOM
    ANOM -->|threshold exceeded| ALERT
    AGG --> IDB
    AGG --> PG
    ALERT -->|push notification| MOB
    IDB --> GRAF
    PG --> GRAF
```

## Діаграма 3: CI/CD Pipeline

```mermaid
flowchart TD
    PUSH[git push] --> TRIGGER[GitHub Actions\nTrigger]
    
    TRIGGER --> LINT[🔍 Lint & Format\nflake8 + black]
    LINT --> UNIT[🧪 Unit Tests\npytest coverage > 80%]
    UNIT --> INTEG[🔗 Integration Tests\nwith Docker services]
    UNIT --> MODEL[🤖 Model Validation\naccuracy > 92%]
    
    INTEG --> BUILD[🐳 Build Docker Images]
    MODEL --> BUILD
    
    BUILD --> STAGING[🚀 Deploy Staging\nautomatically]
    STAGING --> SMOKE[💨 Smoke Tests]
    SMOKE --> |✅ Pass| PROD_GATE{Manual\nApproval}
    SMOKE --> |❌ Fail| ROLLBACK[⏮️ Auto Rollback]
    
    PROD_GATE --> |Approved| CANARY[🐤 Canary 10%]
    CANARY --> MONITOR1[Monitor 24h]
    MONITOR1 --> |OK| CANARY50[🐤🐤 50%]
    CANARY50 --> MONITOR2[Monitor 24h]
    MONITOR2 --> |OK| FULL[✅ 100% Rollout]
    MONITOR1 & MONITOR2 --> |Issues| ROLLBACK
```

## Діаграма 4: Edge AI Decision Flow

```mermaid
flowchart TD
    READ[Sensor Reading\nreceived via MQTT]
    
    READ --> EXTRACT[Extract Features\n8 parameters]
    EXTRACT --> ANOM_CHECK[Anomaly Detection\nZ-score sliding window]
    
    ANOM_CHECK --> |Anomaly!| ALERT[🚨 Alert\nvia MQTT]
    ANOM_CHECK --> AI_CHECK{TFLite Model\nAvailable?}
    
    AI_CHECK --> |Yes| AI[AI Inference\n< 10ms]
    AI_CHECK --> |No| RULE[Rule-Based\nFallback]
    
    AI --> CONFIDENCE{Confidence\n> 0.75?}
    CONFIDENCE --> |Yes| DECISION[Execute Decision]
    CONFIDENCE --> |No| RULE
    
    RULE --> DECISION
    
    DECISION --> LOG[Audit Log\nJSON with full context]
    DECISION --> ACTUATOR[CoAP Command\nto Actuator]
    DECISION --> CLOUD[Publish to Cloud\nvia MQTT bridge]
```

## Діаграма 5: OTA Update Strategy

```mermaid
sequenceDiagram
    participant Registry as Artifact Registry
    participant Cloud as Cloud Service
    participant GW as Edge Gateway
    participant Sensor as ESP32 Sensor

    Cloud->>Registry: New model v2.1.0 published
    Registry->>Cloud: SHA256 checksum
    
    Cloud->>GW: OTA Update available (10% canary)
    GW->>Registry: Download model v2.1.0
    GW->>GW: Verify signature (RSA-256)
    GW->>GW: Shadow mode: run both models
    GW->>Cloud: Metrics report (accuracy, latency)
    
    Note over Cloud: Monitor 24 hours
    
    Cloud->>GW: Canary 50%
    GW->>Cloud: Continue metrics
    
    Note over Cloud: Monitor 24 hours
    
    Cloud->>GW: Full rollout 100%
    Cloud->>Sensor: Firmware OTA (if needed)
    Sensor->>Cloud: Update confirmed
```
