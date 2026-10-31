# Authorized saved data API comparison

The user authorized one test comparing Groq, NVIDIA and Gemini on the current saved screener, without collecting stocks again. Source run 41175802767 has 25 rows and 22 rows with usable news. All models receive identical saved news and the same digest prompt, with smaller five company batches, a 300 character limit, and evidence references. A separate Groq browser search pilot covers the 32 saved missing fields for 14 companies; candidates remain separate from source data and require source review.

Models: Groq openai/gpt-oss-120b, NVIDIA meta/llama-3.3-70b-instruct and Gemini gemini-3.1-flash-lite. Output records models, settings in code, input hashes, attempt counts, response/error bodies, elapsed time, usage and rate headers. Digests require valid original evidence IDs. Format checks alone do not certify factual accuracy or usefulness.

The one request is compare3-20261031T091551Z. Pushes adding a comparison request run only the isolated comparison workflow. No source collector is called, no old source files are overwritten, and no schedules are enabled. The user asked for no continuous GitHub monitoring. Wait for the bounded workflow to finish, then review the final files and provide a brief measured summary.

Offline checks used dummy keys and mocked HTTP only. They checked all three request paths, equal 22 ticker evidence, five Groq research batches, source hashes and saved output. They do not establish live provider behavior.
