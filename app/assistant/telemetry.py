"""Telemetria da aplicação: traces, métricas e logs por OTLP/HTTP para o OpenTelemetry Collector.

A aplicação decide O QUE capturar (`config.CAPTURE_CONTENT`, por ambiente); o Collector é a
última barreira e redige CPF e salário antes de exportar (otel/collector.yaml, ADR-0005).
"""

import json
import logging

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from . import config
from .version import VERSION

log = logging.getLogger("assistant.telemetry")


def setup() -> None:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "service.version": VERSION,
                                "deployment.environment.name": config.APP_ENV})
    endpoint = config.OTEL_EXPORTER_OTLP_ENDPOINT

    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"),
                                                   schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)

    reader = PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics"),
                                           export_interval_millis=5000)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))

    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{endpoint}/v1/logs"),
                                                                     schedule_delay_millis=1000))
    set_logger_provider(logger_provider)
    logging.getLogger().addHandler(LoggingHandler(level=logging.INFO, logger_provider=logger_provider))

    log.info("telemetria configurada: endpoint=%s ambiente=%s captura_de_conteudo=%s versao=%s",
             endpoint, config.APP_ENV, config.CAPTURE_CONTENT, VERSION)


tracer = trace.get_tracer("assistant")
meter = metrics.get_meter("assistant")

# ---- métricas: camada de IA ------------------------------------------------------------------
token_usage = meter.create_histogram("gen_ai.client.token.usage", unit="{token}",
                                     description="Tokens por chamada ao modelo (input, output, cache_read)")
operation_duration = meter.create_histogram("gen_ai.client.operation.duration", unit="s",
                                            description="Duração das chamadas ao provider")
provider_cost = meter.create_counter("assistant.provider.cost", unit="USD",
                                     description="Custo estimado das chamadas ao provider (tabela de preços do provider-fake)")
# ---- métricas: regra de negócio -------------------------------------------------------------
questions = meter.create_counter("assistant.questions", description="Perguntas respondidas, por empresa e origem")
cache_lookups = meter.create_counter("assistant.cache.lookups", description="Consultas aos caches de resposta (hit/miss/skip)")
ask_duration = meter.create_histogram("assistant.ask.duration", unit="s", description="Duração do /ask")
document_changes = meter.create_counter("assistant.documents.changes",
                                        description="Publicações, remoções e recusas de documentos")
guard_blocks = meter.create_counter("assistant.guard.blocks",
                                    description="Bloqueios da defesa contra conteúdo hostil, por etapa")


def set_content(span, key: str, value) -> None:
    """Grava conteúdo (pergunta, mensagens, resposta) no span somente se a política permitir."""
    if not config.CAPTURE_CONTENT:
        return
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    span.set_attribute(key, value)
