import unittest
from sweep.checks import check_file

def rules(path, src):
    return sorted(f["rule"] for f in check_file(path, src)[0])

class T(unittest.TestCase):
    def test_v2_url_py(self):
        self.assertIn("v2-streaming-url", rules("a.py", 'URL = f"wss://api.assemblyai.com/v2/realtime/ws?sample_rate=16000"'))
    def test_comment_ignored(self):
        self.assertEqual(rules("a.py", '# old: wss://api.assemblyai.com/v2/realtime/ws\nx=1'), [])
        self.assertEqual(rules("a.js", '// client.realtime.transcriber()\n/* lemur/v3 */\nconst a=1'), [])
    def test_docstring_ignored(self):
        self.assertEqual(rules("a.py", '"""\nUses RealtimeTranscriber\n"""\nx=1'), [])
    def test_py_realtime(self):
        self.assertIn("py-realtime-class", rules("a.py", "t = aai.RealtimeTranscriber(sample_rate=16000)"))
    def test_new_v3_names_not_flagged(self):
        src = "from assemblyai.streaming.v3 import RealTimeTranscriber\nc = RealTimeTranscriber(opts)\nc.connect(RealTimeParameters(sample_rate=16000, speech_model='assemblyai-stt-3-7-realtime'))"
        self.assertEqual(rules("a.py", src), [])
    def test_js_realtime(self):
        self.assertIn("js-realtime-class", rules("a.ts", "const rt = client.realtime.transcriber({ sampleRate: 16000 })"))
        self.assertEqual(rules("a.ts", "const t = client.streaming.transcriber({ sampleRate: 16000 })"), [])
    def test_summarization(self):
        self.assertIn("top-level-summarization", rules("a.py", "config = aai.TranscriptionConfig(summarization=True)"))
        self.assertIn("top-level-summarization", rules("a.js", 'body = { "auto_chapters": true }'))
        self.assertEqual(rules("a.py", "config = aai.TranscriptionConfig(summarization=False)"), [])
    def test_lemur(self):
        self.assertIn("lemur", rules("a.py", 'r = transcript.lemur.task("summarize")'))
        self.assertIn("lemur", rules("a.py", "lemur = aai.Lemur()"))
        self.assertIn("lemur", rules("a.js", 'await client.lemur.task({prompt})'))
    def test_streaming_model(self):
        self.assertIn("retiring-streaming-model", rules("a.py", 'p = StreamingParameters(speech_model="universal-streaming-english")'))
        self.assertIn("retiring-streaming-model", rules("a.py", "speech_model=SpeechModel.universal_streaming_multilingual"))
        self.assertEqual(rules("a.py", 'p = StreamingParameters(speech_model="assemblyai-stt-3-7-realtime")'), [])
    def test_async_model(self):
        self.assertIn("deprecated-async-model", rules("a.py", "aai.TranscriptionConfig(speech_model=aai.SpeechModel.best)"))
        self.assertIn("deprecated-async-model", rules("a.js", 'params = { speech_model: "nano" }'))
        self.assertEqual(rules("a.js", 'params = { speech_models: ["assemblyai-stt-3-7"] }'), [])
    def test_word_boost(self):
        self.assertIn("word-boost", rules("a.py", 'aai.TranscriptionConfig(word_boost=["Acme"])'))
        self.assertIn("word-boost", rules("a.ts", "wordBoost: ['Acme']"))
    def test_voice_agent(self):
        self.assertIn("voice-agent-api", rules("a.py", 'URL="wss://agents.assemblyai.com/v1/ws"'))
    def test_default_switch(self):
        self.assertTrue(check_file("a.py", "t = aai.Transcriber()\nt.transcribe(url)")[1])
        self.assertFalse(check_file("a.py", "t = aai.Transcriber(config=aai.TranscriptionConfig(speech_models=['assemblyai-stt-3-7']))")[1])
        self.assertFalse(check_file("a.py", "rt = aai.RealtimeTranscriber()")[1])
    def test_notebook(self):
        nb = '{"cells":[{"cell_type":"code","source":["t = aai.RealtimeTranscriber(\\n"]},{"cell_type":"markdown","source":["RealtimeTranscriber"]}]}'
        self.assertEqual(rules("a.ipynb", nb), ["py-realtime-class"])
    def test_u35_pro_in_streaming_is_feb1(self):
        src = "const t = client.streaming.transcriber({ speechModel: 'universal-3-5-pro' })"
        self.assertEqual(rules("a.ts", src), ["retiring-streaming-model"])
        self.assertEqual(rules("a.py", "aai.TranscriptionConfig(speech_model='universal-3-5-pro')"), ["deprecated-async-model"])
    def test_token_endpoint_alone_not_flagged(self):
        self.assertEqual(rules("a.js", "fetch('https://api.assemblyai.com/v2/realtime/token')"), [])
    def test_vendored(self):
        from sweep.checks import vendored
        self.assertTrue(vendored("a/b", "env/Lib/site-packages/assemblyai/types.py"))
        self.assertTrue(vendored("a/b", "web/node_modules copy/assemblyai/x.ts"))
        self.assertTrue(vendored("AssemblyAI/assemblyai-python-sdk", "assemblyai/types.py"))
        self.assertFalse(vendored("a/b", "app/stt.py"))
    def test_logs_and_own_classes_skipped(self):
        self.assertEqual(rules("a.js", "console.log(`URL: wss://api.assemblyai.com/v2/realtime/ws`)"), [])
        self.assertEqual(rules("a.py", "class RealtimeTranscriber:\n    pass"), [])
    def test_vendored_copies(self):
        from sweep.checks import vendored
        self.assertTrue(vendored("a/b", "pipecat-main/src/pipecat/services/assemblyai/models.py"))
        self.assertTrue(vendored("a/b", "outputs/runs/x/stream_chunks.py"))
    def test_other_ext(self):
        self.assertEqual(rules("README.md", "api.assemblyai.com/v2/realtime"), [])

if __name__ == "__main__":
    unittest.main()
