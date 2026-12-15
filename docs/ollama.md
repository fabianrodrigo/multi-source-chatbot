# Ollama Setup

How to prepare the computer that serves the models for this project. Part of T1 in [tasks.md](./tasks.md).

| Model | Used for | Size |
|---|---|---|
| `qwen3.8:27b` | Agent: decides, calls tools and writes answers | 18 GB |
| `bge-m3` | Embeddings for RAG: turns text into vectors of 1024 dimensions | 1.2 GB |

## Requirements

- At least 24 GB of GPU or unified memory, preferably 32 GB
- About 20 GB of free disk space
- The same local network as the computer that runs the project

## 1. Install or update Ollama

Download it from https://ollama.com/download, or choose **Restart to update** in the menu bar icon. Then check the version:

```bash
ollama --version
```

This setup was tested with 0.40.22.

## 2. Download the models

```bash
ollama pull qwen3.8:27b
ollama pull bge-m3
```

Check that both are installed, and that `qwen3.8:27b` lists `tools` under Capabilities:

```bash
ollama list
ollama show qwen3.8:27b
```

## 3. Configure the server

| Variable | Value | Why |
|---|---|---|
| `OLLAMA_HOST` | `0.0.0.0:11434` | Accepts connections from the network. By default, Ollama only accepts local ones. |
| `OLLAMA_KEEP_ALIVE` | `30m` | Keeps models in memory between questions. The default is 5 minutes, and loading the LLM again took about 14 seconds. |
| `OLLAMA_NUM_PARALLEL` | `1` | Each parallel request needs more memory for its context. |

### macOS

```bash
launchctl setenv OLLAMA_HOST "0.0.0.0:11434"
launchctl setenv OLLAMA_KEEP_ALIVE "30m"
launchctl setenv OLLAMA_NUM_PARALLEL "1"
```

Quit Ollama from the menu bar and open it again. These values are lost when the Mac restarts, so run the commands again after a reboot and restart Ollama.

### Linux

Run `sudo systemctl edit ollama.service` and add:

```ini
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
Environment="OLLAMA_KEEP_ALIVE=30m"
Environment="OLLAMA_NUM_PARALLEL=1"
```

Then apply the changes:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

### Windows

Quit Ollama, add the three variables in **Edit environment variables for your account**, and open Ollama again.

## 4. Prepare the network

- [ ] Reserve a fixed IP for this computer in the router
- [ ] Allow incoming connections to Ollama (port 11434) in the firewall, from the local network only
- [ ] Disable automatic sleep while the chatbot is in use

**Do not forward port 11434 in the router.** Ollama's local API has no authentication, so anyone who reaches the port can use it, including to delete models.

## 5. Configure the project

On the computer that runs the project, set these values in `.env`:

```bash
LLM_BASE_URL=http://<ollama-host-ip>:11434
LLM_MODEL=qwen3.8:27b
LLM_CONTEXT_TOKENS=32768
EMBEDDINGS_BASE_URL=http://<ollama-host-ip>:11434
EMBEDDINGS_MODEL=bge-m3
```

The project sends two options with each LLM request, so they need no server configuration:

- **Context (`num_ctx`):** 32768 tokens. Ollama's default can be as low as 4096, which may cut off instructions or tool definitions.
- **Thinking (`think`):** disabled. In our [preliminary test](./t1-local-infrastructure.md#preliminary-model-test) it was twice as fast with the same accuracy.

## 6. Verify from the project's computer

Set the address once:

```bash
OLLAMA_URL=http://<ollama-host-ip>:11434
```

**Connection and models.** The response must include `qwen3.8:27b` and `bge-m3:latest`:

```bash
curl "$OLLAMA_URL/api/tags"
```

**Embeddings.** The response must include a list of numbers:

```bash
curl "$OLLAMA_URL/api/embed" -d '{"model": "bge-m3", "input": "Certified electrician"}'
```

**Tool calling.** The response must include `tool_calls` with `assign_contractor`, `Maria Lopez` and `Riverside Tower`:

```bash
curl "$OLLAMA_URL/api/chat" -d '{
  "model": "qwen3.8:27b",
  "stream": false,
  "think": false,
  "options": {"num_ctx": 32768},
  "messages": [
    {"role": "user", "content": "Assign Maria Lopez to the Riverside Tower project."}
  ],
  "tools": [{
    "type": "function",
    "function": {
      "name": "assign_contractor",
      "description": "Assign a contractor to a project.",
      "parameters": {
        "type": "object",
        "properties": {
          "contractor_name": {"type": "string"},
          "project_name": {"type": "string"}
        },
        "required": ["contractor_name", "project_name"]
      }
    }
  }]
}'
```

**Memory.** Right after the previous tests, run this on the Ollama computer. Both models must appear, with `100% GPU` under PROCESSOR:

```bash
ollama ps
```

## Troubleshooting

| Problem | What to check |
|---|---|
| `Connection refused` | Ollama is running and `OLLAMA_HOST` is set. On macOS, set it again after a reboot. |
| The connection times out | The IP, the firewall, and that the computer is awake and on the same network |
| `model not found` | The exact name in `ollama list` |
| The first answer is slow | Normal: the model is loading into memory. Increase `OLLAMA_KEEP_ALIVE` if it happens often. |
| Every answer is slow | `ollama ps` shows `100% GPU`. If not, close other applications or reduce `LLM_CONTEXT_TOKENS`. |
| The agent ignores instructions or tools | CONTEXT in `ollama ps` shows 32768 |
| Other errors on macOS | `~/.ollama/logs/server.log` |

## References

- [Ollama FAQ](https://docs.ollama.com/faq)
- [Context length](https://docs.ollama.com/context-length)
- [qwen3.8](https://ollama.com/library/qwen3.8)
- [bge-m3](https://ollama.com/library/bge-m3)
