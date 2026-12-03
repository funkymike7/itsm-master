# RabbitMQ (Phase 1)

Loopback only: `127.0.0.1:5672` (AMQP) and `127.0.0.1:15672` (management).

The outbox publisher (`python -m itsm_api.modules.outbox.publisher`) drains `integration.outbox` and publishes to topic exchange `itsm.events` with routing key `itsm.{tenant_id}.{event_type}`. Phase 1 events: `audit.recorded` and heartbeat `platform.ready`.

Credentials come from `.env` (`RABBITMQ_USER`, `RABBITMQ_PASSWORD`). Never commit secrets.
