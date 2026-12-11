import os
import uuid
import pytest
import pika
from datetime import datetime, timezone
from fixforward_ml.messaging import RabbitMQPublisher
from fixforward_ml.schemas import AnomalyResult

@pytest.mark.skipif(not os.getenv("RABBITMQ_URL"), reason="RABBITMQ_URL is not configured")
def test_publisher_delivers_anomaly_event_to_bound_queue():
    url=os.environ["RABBITMQ_URL"]
    params=pika.URLParameters(url)
    connection=pika.BlockingConnection(params)
    queue=f"r8-ci-{uuid.uuid4()}"
    exchange=os.getenv("RABBITMQ_EXCHANGE","fixforward.events")
    routing=os.getenv("ANOMALY_ROUTING_KEY","ml.anomaly.detected.v1")
    try:
        channel=connection.channel()
        channel.exchange_declare(exchange=exchange,exchange_type="topic",durable=True)
        channel.queue_declare(queue=queue,exclusive=True,auto_delete=True)
        channel.queue_bind(queue=queue,exchange=exchange,routing_key=routing)
        result=AnomalyResult(record_id="r8-e2e",entity_type="repair_job",occurred_at=datetime.now(timezone.utc),is_anomaly=True,anomaly_score=.97,model="ci",reasons=["integration test"],feature_values={"repair_cost":9999})
        RabbitMQPublisher(url,exchange).publish(result)
        method,properties,body=channel.basic_get(queue=queue,auto_ack=True)
        assert method is not None
        assert properties.content_type=="application/json"
        assert b'"record_id":"r8-e2e"' in body
    finally:
        connection.close()
