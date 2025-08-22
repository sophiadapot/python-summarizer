import streamlit as st
import openai
from openai import OpenAI
import time

with st.sidebar:

    openai_api_key = st.text_input("OpenAI API Key", key="chatbot_api_key", type="password")
# Initialize OpenAI client

model = "gpt-3.5-turbo"

#  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
#                        CUSTOMIZE YOUR APP COLOR AND FONT BELOW
#  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
# Customize your app font, font color, and background color using markdown
st.markdown("""
<style>
/* Apply font and color to all elements inside the app */
.stApp {
   font-family: '________' !important; /* FILL IN in any font you want */
   color: _______ !important;  /* FILL IN any color you want */
   background-color: #ffffff !important;   /* optional: Change app background color */
}

/* Apply font and text color inheritance to child elements */
.stApp * {
   font-family: inherit !important;
   color: inherit !important;
}
</style>
""", unsafe_allow_html=True)

# Function to create a new vector store and upload files
def create_vector_store(files):
    vector_store = client.vector_stores.create(name="Corpus")
    file_streams = [(file.name, file) for file in files]
    client.vector_stores.file_batches.upload_and_poll(
        vector_store_id=vector_store.id, files=file_streams
    )
    return vector_store

# Function to add files to an existing vector store
def add_files_to_vector_store(vector_store_id, files):
    file_streams = [(file.name, file) for file in files]
    batch = client.vector_stores.file_batches.upload_and_poll(
        vector_store_id=vector_store_id, files=file_streams
    )
    return batch

# Function to get assistant response with citations
def get_assistant_response(assistant, input_text, thread_id):
    message = client.beta.threads.messages.create(
        thread_id=thread_id,
        role="user",
        content=input_text
    )

    run = client.beta.threads.runs.create(
        thread_id=thread_id,
        assistant_id=assistant.id,
    )

    # Wait for the run to complete
    while True:
        run_status = client.beta.threads.runs.retrieve(
            thread_id=thread_id,
            run_id=run.id
        )
        if run_status.status == 'completed':
            break
        elif run_status.status in ['failed', 'cancelled', 'expired']:
            print(f"Run failed with status: {run_status.status}")
            return None, []
        time.sleep(1)

    # Get most recent message
    messages = client.beta.threads.messages.list(
        thread_id=thread_id,
        order="desc",
        limit=1
    )

    latest_message = messages.data[0]
    if latest_message.role != "assistant" or latest_message.run_id != run.id:
        return None, []

    message_content = latest_message.content[0].text
    annotations = message_content.annotations

    # Reset citations for this single response
    citations = {}
    citation_counter = 0

    # Process annotations
    for annotation in annotations:
        if file_citation := getattr(annotation, "file_citation", None):
            if file_citation.file_id not in citations:
                cited_file = client.files.retrieve(file_citation.file_id)
                citations[file_citation.file_id] = (citation_counter, cited_file.filename)
                # Replace the annotation text with clean citation format
                message_content.value = message_content.value.replace(annotation.text, f"[{citation_counter}]")
                citation_counter += 1
            else:
                # Use existing citation number for duplicate file
                existing_index = citations[file_citation.file_id][0]
                message_content.value = message_content.value.replace(annotation.text, f"[{existing_index}]")

    # Format citations for return - sorted by index
    formatted_citations = []
    if citations:
        for _, (index, filename) in sorted(citations.items(), key=lambda x: x[1][0]):
            formatted_citations.append(f"[{index}] {filename}")

        # Always append correct references to the response
        message_content.value += "\n\nReferences:\n"
        for citation in formatted_citations:
            message_content.value += f"• {citation}\n"

    return message_content.value, formatted_citations

# Initialize session state
for key in ['assistant', 'thread_id', 'messages', 'files_uploaded', 'vector_store', 'uploaded_file_names']:
    if key not in st.session_state:
        st.session_state[key] = [] if key == 'messages' else set() if key == 'uploaded_file_names' else None

#  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
#                         CREATE YOUR APP TITLE AND SUBHEADER BELOW
#  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
st.title("python helper") # TO-DO - FILL IN YOUR APP TITLE
st.subheader("what do you need help with?") # TO-DO - FILL IN YOUR APP SUBHEADER - What message should the user see first?

# Streamlit file uploader
uploaded_files = st.file_uploader("Upload files", type=["pdf", "docx", "pptx", "txt"], accept_multiple_files=True)

if uploaded_files:
    if not openai_api_key:
        st.info("Please add your OpenAI API key to continue.")
        st.stop()
    client = OpenAI(api_key=openai_api_key)
    new_files = [file for file in uploaded_files if file.name not in st.session_state.uploaded_file_names]

    if new_files:
        if st.session_state.vector_store is None:
            st.session_state.vector_store = create_vector_store(new_files)
        else:
            add_files_to_vector_store(st.session_state.vector_store.id, new_files)

        st.session_state.uploaded_file_names.update(file.name for file in new_files)
        st.success(f"Uploaded {len(new_files)} new file(s).")

#  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
#                         CREATE YOUR SPECIFIC ASSISTANT BELOW
#  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

    # Create assistant if it doesn't exist
    if st.session_state.assistant is None:
        st.session_state.assistant = client.beta.assistants.create( # TO-DO - FILL IN YOUR ASSISTANT NAME, INSTRUCTIONS, AND TOOLS
            name="lil python helper", # TO-DO - What should your assistant be called?
            instructions="You are an assitant that answers the users questions about coding and helps them debug"
            """TO-DO - FILL IN YOUR ASSISTANT INSTRUCTIONS HERE
            What should your assistant do? How should it behave?
            What rules should it follow when answering questions?
            """,
            model=model,
            tools=[{"type": "file_search"}], # TO-DO - What tool does the assistant need to efficiently search files using the vector store?
        )

    # Update assistant's vector store connection
    client.beta.assistants.update(
        assistant_id=st.session_state.assistant.id,
        tool_resources={"file_search": {"vector_store_ids": [st.session_state.vector_store.id]}}
    )

    # Create thread if it doesn't exist
    if st.session_state.thread_id is None:
        thread = client.beta.threads.create()
        st.session_state.thread_id = thread.id

    # Show uploaded files
    st.write("Uploaded files:")
    for file in uploaded_files:
        st.write(f"• {file.name}")

    st.session_state.files_uploaded = True

# Display conversation history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        # Don't display citations separately - they're now included in the assistant's response

# Chat input
if st.session_state.files_uploaded:
    if user_input := st.chat_input("Ask a question about your code..."): # TO-DO - Customize this placeholder text for your specific use case!
        st.session_state.messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                reply, citations = get_assistant_response(
                    st.session_state.assistant,
                    user_input,
                    st.session_state.thread_id
                )

            st.markdown(reply)
            st.session_state.messages.append({
                "role": "assistant",
                "content": reply,
                "citations": citations
            })

# Clear conversation
if st.session_state.messages:
    if st.button("Clear Conversation"):
        st.session_state.messages = []
        st.session_state.thread_id = client.beta.threads.create().id
        st.rerun()
