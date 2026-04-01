document.addEventListener('DOMContentLoaded', () => {
    // --- Model Selector ---
    // (Static for now in this version, as per design)

    // --- Chat Interactions ---
    const queryInput = document.getElementById('queryInput');
    const sendBtn = document.querySelector('.send-btn');
    const chatMessages = document.querySelector('.chat-messages');

    if (queryInput && sendBtn && chatMessages) {
        sendBtn.addEventListener('click', sendMessage);
        queryInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage();
        });
    }

    function sendMessage() {
        const text = queryInput.value.trim();
        if (!text) return;

        // Add User Message
        const userMsg = document.createElement('div');
        userMsg.className = 'chat-msg chat-msg--user';
        userMsg.innerHTML = `
            <div class="chat-msg__body">
                <p>${escapeHtml(text)}</p>
            </div>
        `;
        chatMessages.appendChild(userMsg);
        queryInput.value = '';

        // Simulate AI Response
        setTimeout(() => {
            const aiMsg = document.createElement('div');
            aiMsg.className = 'chat-msg chat-msg--assistant';
            aiMsg.innerHTML = `
                <div class="chat-msg__body">
                    <p>Thinking...</p>
                </div>
            `;
            chatMessages.appendChild(aiMsg);
            chatMessages.scrollTop = chatMessages.scrollHeight; // Auto-scroll
        }, 600);

        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    // --- Context Panel Interactions ---
    const fileCards = document.querySelectorAll('.file-card');
    fileCards.forEach(card => {
        card.addEventListener('click', () => {
            fileCards.forEach(c => c.classList.remove('active'));
            card.classList.add('active');
        });
    });

    const fileRows = document.querySelectorAll('.file-row');
    fileRows.forEach(row => {
        row.addEventListener('click', () => {
            // Just visual feedback
            row.style.background = 'var(--accent-dim)';
            setTimeout(() => {
                row.style.background = '';
            }, 200);
        });
    });

    function escapeHtml(text) {
        return text
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }
});
