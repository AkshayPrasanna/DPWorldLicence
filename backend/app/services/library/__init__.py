"""Retrieval-augmented Q&A across a person's saved licences ("Ask your licences").

Pipeline: index (each saved licence -> text -> vector) -> plan (optional hard filters) ->
retrieve (semantic + keyword, fused) -> generate (answer from the retrieved licences only,
with citations). See answer.py for the orchestration and the README for why it exists.
"""
