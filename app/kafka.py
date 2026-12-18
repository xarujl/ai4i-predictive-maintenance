"""Kafka utilities; every event is keyed by machine for per-entity ordering."""

import json
import logging
import time

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer

from app.contracts import encode_event
from app.settings import settings

logger = logging.getLogger(__name__)


def producer() -> Producer:
    return Producer({"bootstrap.servers": settings.kafka_bootstrap, "enable.idempotence": True,
                     "acks": "all"})


_producer = producer()


def publish(topic: str, key: str, event: object) -> None:
    payload = encode_event(event)
    delivery: list[object] = []

    def delivered(error, _message) -> None:
        delivery.append(error)

    enqueued = False
    while not delivery:
        try:
            if not enqueued:
                _producer.produce(topic, key=key.encode(), value=payload, callback=delivered)
                enqueued = True
            _producer.poll(1)
        except BufferError:
            _producer.poll(1)
    if delivery[0] is not None:
        raise KafkaException(delivery[0])


def flush() -> None:
    _producer.flush(10)


def consumer(group_id: str, topics: list[str]) -> Consumer:
    client = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap,
        "group.id": group_id,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
        "allow.auto.create.topics": True,
    })
    client.subscribe(topics)
    return client


def consume_forever(group_id: str, topics: list[str], process) -> None:
    from app.metrics import MESSAGES, ERRORS

    client = consumer(group_id, topics)
    try:
        while True:
            message = client.poll(1.0)
            if message is None:
                continue
            if message.error():
                if message.error().code() != KafkaError._PARTITION_EOF:
                    raise KafkaException(message.error())
                continue
            try:
                process(message.topic(), json.loads(message.value()))
                client.commit(message=message, asynchronous=False)
                MESSAGES.labels(group_id, "success").inc()
            except Exception:
                ERRORS.labels(group_id).inc()
                logger.exception("Message processing failed; offset will be retried")
                time.sleep(1)
    finally:
        client.close()
