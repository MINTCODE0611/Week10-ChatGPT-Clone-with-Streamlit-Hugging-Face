# AI Interaction Log

## Week 10: ChatGPT Clone with Streamlit + Hugging Face

---

### Task: Task 1A – Page Setup & API Connection
**Prompt:** "How do I use st.secrets in Streamlit to load an API token? And how should I handle the case where the secrets file doesn't exist so the app doesn't crash?"
**AI Suggestion:** The AI suggested wrapping st.secrets["HF_TOKEN"] in a try/except block that catches both KeyError and FileNotFoundError, then using st.error() to show a message and st.stop() to stop the app.
**My Modifications & Reflections:** I set up the page config and API request structure myself using the assignment instructions and the Hugging Face docs. The try/except tip was useful — I originally only caught KeyError but the app still crashed when secrets.toml was completely missing. Adding FileNotFoundError fixed that. I also added a check so the app won't try to use the placeholder token value. For the test message part, I followed the example request from the assignment to send "Hello!" on first load and show the response. That part was pretty straightforward once the token was loading correctly.

---

### Task: Task 1B – Multi-Turn Conversation UI
**Prompt:** "What's the difference between st.chat_message and st.chat_input? And how does session_state work to keep data between reruns?"
**AI Suggestion:** The AI explained that st.chat_message() creates a chat bubble (you pass "user" or "assistant"), st.chat_input() makes the text box at the bottom, and session_state is like a dictionary that doesn't reset when Streamlit reruns the script.
**My Modifications & Reflections:** This was more of a concept question since I wasn't sure how Streamlit handles reruns. Once I understood that session_state persists, I set up a for loop to display all previous messages and put chat_input at the bottom. The important thing was sending the full message history with each API call — at first I was only sending the latest message and the model had no memory of the conversation. After I changed it to send everything, the model could remember things like my name from earlier in the chat.

---

### Task: Task 1C – Chat Management
**Prompt:** "How can I make one button look different from the others in a Streamlit sidebar to show it's selected?"
**AI Suggestion:** The AI mentioned using the type parameter — type="primary" for the active item and type="secondary" for the rest. It also suggested st.columns() to put things side by side.
**My Modifications & Reflections:** I built the sidebar with a New Chat button, a divider, then a list of chats. Each row has the chat button and a ✕ delete button using columns. The type="primary" tip was really helpful — I was originally trying to use different text formatting but it didn't look that different. For the delete logic, I had to think through the edge cases: what happens if you delete the chat you're currently looking at? I ended up having it switch to the first remaining chat, or create a new one if there are none left. Took a few tries to get that working without errors.

---

### Task: Task 1D – Chat Persistence
**Prompt:** "What's a good way to save chat history to JSON files? Should I put everything in one file or use separate files?"
**AI Suggestion:** The AI recommended separate files per chat using the chat ID as the filename, so deleting one chat doesn't require rewriting the whole file.
**My Modifications & Reflections:** Separate files made more sense to me since each chat is independent. I wrote functions to save, load, and delete chat files. Each file stores the chat ID, title, timestamp, and messages. I sort them by timestamp when loading so the newest shows first. I also added auto-generated titles — after the first message, the model summarizes it into a short title. Sometimes the model gives a longer title than I asked for, so I added [:50] to cut it off. The main thing I tested was closing the browser and reopening — all my chats were still there and I could continue talking in them.

---

### Task: Task 2 – Response Streaming
**Prompt:** "How do I parse the streaming response from Hugging Face API? I set stream=True but I'm getting raw text lines instead of clean data."
**AI Suggestion:** The AI explained the SSE format — each line starts with "data: " and contains a JSON object with a choices array that has a delta field. The last line says "data: [DONE]".
**My Modifications & Reflections:** This one took me a while to get right. Once I understood the format, I used iter_lines() to go through each line, pull out the "data: " prefix, parse the JSON, and get the content token. I display tokens using st.empty() — it replaces the text each time with the growing response so it looks like typing. I had to add a small sleep(0.02) between tokens because the model is so fast that without it, the whole response just appeared at once and you couldn't even see the streaming effect. Also made sure errors during streaming show a warning message in the chat instead of crashing.

---

### Task: Task 3 – User Memory
**Prompt:** "How can I get the model to extract structured data from a conversation? When I ask it to return JSON it sometimes adds extra explanation text around it."
**AI Suggestion:** The AI suggested finding the first { and last } in the response to extract just the JSON part, since the model often wraps it in explanation.
**My Modifications & Reflections:** I set up a second API call after each response that asks the model to pull out any personal facts as JSON. The JSON parsing tip saved me a lot of debugging — my first attempt just used json.loads() on the whole response and it kept failing. Finding the braces to extract the JSON portion works much better. I store everything in memory.json as key-value pairs and merge new info with existing data. The memory gets added to the system prompt so the model knows about the user in future conversations. I added an expander in the sidebar to show what's stored and a clear button to reset it. Tested it by mentioning my hobbies in one chat and then starting a new chat — the model already knew about them.
