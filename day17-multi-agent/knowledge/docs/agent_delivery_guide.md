# Agent Delivery Guide

## When to use an agent
Use a fixed workflow when the steps are known. Use an agent only when the model really has to decide
which tool to call next. Most customer projects need a workflow with one or two decision points.

## Designing tools
One tool does one job. The name, the description and the parameter descriptions are what the model reads,
so write them for a very literal new teammate and include an example value.
Return short, structured text that the model can quote.

## Read-only first
Start every integration with read-only tools: search, lookup, list. Add tools that write or send
only after the read-only version is trusted, and put those behind a human approval step.

## Limits and logging
Cap the number of model calls per request and the number of retries per tool.
Log every tool call with its arguments, duration and result size, so a bad answer can be traced back.

## Human approval
Pause before any action that changes data, sends a message or costs money.
The reviewer can approve, reject or ask for changes, and the run continues from the saved checkpoint.
