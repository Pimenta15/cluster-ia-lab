import json
import logging
import threading

import pika

from . import config

log = logging.getLogger(__name__)


def open_channel() -> tuple[pika.BlockingConnection, pika.adapters.blocking_connection.BlockingChannel]:
    connection = pika.BlockingConnection(pika.URLParameters(config.AMQP_URL))
    channel = connection.channel()
    for queue in config.ALL_QUEUES:
        channel.queue_declare(queue=queue, durable=True)
    return connection, channel


def publish(channel, queue: str, document_id: int) -> None:
    channel.basic_publish(
        exchange="",
        routing_key=queue,
        body=json.dumps({"document_id": document_id}),
        properties=pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent),
    )


def publish_once(queue: str, document_id: int) -> None:
    connection, channel = open_channel()
    try:
        publish(channel, queue, document_id)
    finally:
        connection.close()


def queue_depths() -> dict[str, int]:
    connection, channel = open_channel()
    try:
        return {
            queue: channel.queue_declare(queue=queue, durable=True, passive=True).method.message_count
            for queue in config.ALL_QUEUES
        }
    finally:
        connection.close()


def consume(queue: str, handle_message) -> None:
    """Consume one message at a time. The handler runs in a thread while the connection
    keeps answering heartbeats, so slow stages (LLM) do not get disconnected."""
    connection, channel = open_channel()
    channel.basic_qos(prefetch_count=1)

    def on_message(ch, method, _properties, body):
        document_id = json.loads(body)["document_id"]
        outcome = {}

        def run():
            try:
                outcome["next_queue"] = handle_message(document_id)
            except Exception as exc:  # the handler already recorded the failure
                outcome["error"] = exc

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        while worker.is_alive():
            connection.process_data_events(time_limit=1)
        if outcome.get("next_queue"):
            publish(ch, outcome["next_queue"], document_id)
        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=queue, on_message_callback=on_message)
    log.info("consuming queue %s", queue)
    channel.start_consuming()
