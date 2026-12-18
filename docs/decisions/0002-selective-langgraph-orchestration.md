# ADR 0002: Selective LangGraph Orchestration

- **Status**: Accepted
- **Date**: 2026-12-18

## Context
The proposed stack includes LangGraph, LiteLLM, and a custom RAG pipeline. Using LangGraph for every pipeline—or as an autonomous agent—adds state-serialization and debugging overhead where simple deterministic code is clearer.

## Decision
- Use **LangGraph** only for stateful multi-step workflows with map-reduce or conditional repair branches: **Multi-Paper Comparison** and **Literature Review Synthesis**.
- Keep **PDF Ingestion**, **Structured Paper Extraction**, and **Single-Turn Grounded Q&A** as plain deterministic Python/Celery pipelines with Pydantic validation.
- Do not build autonomous agent loops.

## Consequences
- **Positive**: Simpler debugging, lower latency, and predictable execution for 80% of requests, while retaining LangGraph's strengths for multi-paper synthesis.
