"""Triage pipeline: pick strategies/structures and a Claude model for a task, then compose instructions.

Layout follows functional core / imperative shell:
  pure  : catalog, languages, filtering, selection, routing, compose.build, conform.decide, report.render
  shell : context.gather, jev, claude, gh, __main__
"""
