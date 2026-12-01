from datetime import datetime, timezone


def ahora_utc():
    """Fecha/hora actual en UTC. Único default de fechas permitido en los modelos."""
    return datetime.now(timezone.utc)
