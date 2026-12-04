# AssemblyAI migration notes (checked 2026-12-04)

Sources: https://www.assemblyai.com/llms/models.md (updated 2026-11-25), https://www.assemblyai.com/docs/getting-started/model-versions-and-deprecations, https://www.assemblyai.com/docs/streaming/guides/v2_to_v3_migration, the assemblyai Python SDK 1.10.11 (PyPI, 2026-11-17) and the assemblyai JS SDK 4.43.4 (npm).

## Streaming (live audio)
- The v2 endpoint wss://api.assemblyai.com/v2/realtime/ws is inactive. Connections fail.
- v3 endpoint: wss://streaming.assemblyai.com/v3/ws. Query params: sample_rate (e.g. 16000), speech_model, optional encoding. Auth header "Authorization: <API key>".
- Models: "assemblyai-stt-3-7-realtime" (notetakers, captions, agent assist, $0.30/hr) and "assemblyai-stt-3-7-realtime-agent" (voice agents, $0.45/hr). universal-streaming-english, universal-streaming-multilingual and universal-3-5-pro realtime retire Feb 1, 2027.
- Messages: message_type -> type; "SessionBegins" -> "Begin" (field id, expires_at); "PartialTranscript" and "FinalTranscript" both become "Turn" with transcript, end_of_turn (bool), turn_is_formatted, turn_order; new "Termination" (audio_duration_seconds, session_duration_seconds). Errors arrive on the websocket error event, not as a message. Client ends with {"type": "Terminate"}. Audio is raw binary frames (50 ms chunks recommended: 800 frames at 16 kHz).
- Unterminated sessions auto-close after 3 hours and are billed in full, so always send Terminate.
- Turn detection on the agent model: min_turn_silence (default 100 ms), max_turn_silence (default 1000 ms), vad_threshold (0.3). Old v2 end_utterance_silence_threshold has no v3 equivalent with the same name.
- Python SDK 1.x: aai.RealtimeTranscriber no longer exists. Use:
  from assemblyai.streaming.v3 import RealTimeTranscriber, RealTimeTranscriberOptions, RealTimeParameters, RealTimeEvents, BeginEvent, TurnEvent, TerminationEvent, RealTimeError
  client = RealTimeTranscriber(RealTimeTranscriberOptions(api_key=KEY))
  client.on(RealTimeEvents.Begin, on_begin)  # handlers take (client, event)
  client.on(RealTimeEvents.Turn, on_turn)
  client.on(RealTimeEvents.Termination, on_terminated)
  client.on(RealTimeEvents.Error, on_error)
  client.connect(RealTimeParameters(sample_rate=16000, speech_model="assemblyai-stt-3-7-realtime"))
  client.stream(audio_iterable_of_bytes)   # e.g. aai.extras.MicrophoneStream(sample_rate=16000)
  client.disconnect(terminate=True)
  (StreamingClient, StreamingClientOptions, StreamingParameters, StreamingEvents remain as aliases.)
- JS SDK: client.realtime.transcriber(...) still exists but defaults to the inactive v2 URL. Use client.streaming.transcriber({ sampleRate: 16000, speechModel: "assemblyai-stt-3-7-realtime" }); events "open", "turn" (turn.transcript, turn.end_of_turn), "termination", "error", "close"; await transcriber.connect(); transcriber.sendAudio(chunk); await transcriber.close().

## Pre-recorded (async)
- Set the model explicitly: speech_models: ["assemblyai-stt-3-7", "universal-2"] (STT-3.7 for its 32 languages, Universal-2 for the rest). In the Python SDK: aai.TranscriptionConfig(speech_models=["assemblyai-stt-3-7", "universal-2"]). Singular speech_model is deprecated for pre-recorded.
- best, nano, slam-1, universal-3-pro, universal-3-5-pro are deprecated; requests for retired models are routed to the replacement. On Dec 8, 2026 existing accounts with no speech_models that defaulted to universal-3-5-pro or universal-3-pro move to assemblyai-stt-3-7.
- word_boost (and boost_param) are Universal-2 parameters; STT-3.7 does not support them and such requests can route to Universal-2. Use keyterms_prompt (list of phrases; up to 1,000 on STT-3.7, 200 on Universal-2, 100 on streaming). prompt and keyterms_prompt cannot be combined on pre-recorded.
- Top-level summarization / summary_model / summary_type and auto_chapters return errors since Oct 20, 2026. Replacement: POST https://llm-gateway.assemblyai.com/v1/understanding with {"transcript_id": id, "speech_understanding": {"request": {"summarization": {"summary_type": "bullets" | "paragraph", "effort": "low" | "medium"}}}}; read response speech_understanding.response.summarization.summary. Or send transcript.text to LLM Gateway.

## LeMUR -> LLM Gateway
- LeMUR was deprecated March 31, 2026; LLM Gateway is the current product. The Python SDK removed aai.Lemur and transcript.lemur in 1.0.0.
- Python: gateway = aai.LLMGateway(); completion = gateway.chat.completions.create(model=MODEL, messages=[{"role": "user", "content": prompt + "\n\n" + transcript.text}], max_tokens=1000); text = completion.choices[0].message.content
- HTTP / other languages: OpenAI-compatible chat completions at https://llm-gateway.assemblyai.com/v1 with header "authorization: <API key>". Keep the model the developer was using if it is still offered; otherwise leave a clearly marked constant for them to choose.

## Voice Agent API
- wss://agents.assemblyai.com/v1/ws is being retired. Replacement is assemblyai-stt-3-7-realtime-agent + LLM Gateway + Text-to-Speech, via the LiveKit or Pipecat reference setups. This is a rebuild, not a patch: describe it, do not rewrite.
