let agents = [
  { id: 1, name: 'Nexus-Core', role: 'System Orchestrator', model: 'Gemini 3.1 Pro', status: 'online', icon: '🧠' },
  { id: 2, name: 'Data-Synth', role: 'Analytics Engine', model: 'Claude 3 Opus', status: 'online', icon: '📊' },
  { id: 3, name: 'Code-Weaver', role: 'Frontend Generation', model: 'GPT-4 Omni', status: 'offline', icon: '💻' },
];

let nextId = 4;

const grid = document.getElementById('agentGrid');
const agentCountText = document.getElementById('agentCountText');
const searchInput = document.getElementById('searchInput');

// Modal Elements
const modal = document.getElementById('agentModal');
const openModalBtn = document.getElementById('openModalBtn');
const closeModalBtn = document.getElementById('closeModalBtn');
const cancelModalBtn = document.getElementById('cancelModalBtn');
const form = document.getElementById('agentForm');
const modalTitle = document.getElementById('modalTitle');
const submitBtnText = document.getElementById('submitBtnText');

// Form Inputs
const inputId = document.getElementById('agentId');
const inputName = document.getElementById('agentName');
const inputModel = document.getElementById('agentModel');
const inputRole = document.getElementById('agentRole');

// Icons array for random assignment
const icons = ['🤖', '⚡', '🔮', '🧬', '🌌', '🔥'];

function renderAgents(filterText = '') {
  grid.innerHTML = '';
  
  const filtered = agents.filter(a => 
    a.name.toLowerCase().includes(filterText.toLowerCase()) || 
    a.role.toLowerCase().includes(filterText.toLowerCase())
  );

  filtered.forEach(agent => {
    const card = document.createElement('div');
    card.className = 'agent-card';
    card.innerHTML = `
      <div class="card-header">
        <div class="card-icon">${agent.icon}</div>
        <div class="card-actions">
          <button class="icon-btn edit-btn" data-id="${agent.id}" title="Edit">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path></svg>
          </button>
          <button class="icon-btn delete delete-btn" data-id="${agent.id}" title="Delete">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
          </button>
        </div>
      </div>
      <div class="card-info">
        <h3>${agent.name}</h3>
        <p>${agent.role}</p>
      </div>
      <div class="card-meta">
        <span class="model-tag">${agent.model}</span>
        <div class="status ${agent.status}">
          <span class="status-dot"></span>
          ${agent.status === 'online' ? 'Online' : 'Offline'}
        </div>
      </div>
    `;
    grid.appendChild(card);
  });

  // Attach Listeners
  document.querySelectorAll('.edit-btn').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const id = parseInt(e.currentTarget.dataset.id);
      openEditModal(id);
    });
  });

  document.querySelectorAll('.delete-btn').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const id = parseInt(e.currentTarget.dataset.id);
      deleteAgent(id);
    });
  });

  const onlineCount = agents.filter(a => a.status === 'online').length;
  agentCountText.textContent = `${onlineCount} Online`;
}

// Modal Logic
function openModal() {
  modal.classList.add('active');
}

function closeModal() {
  modal.classList.remove('active');
  form.reset();
  inputId.value = '';
  modalTitle.textContent = 'Deploy New Agent';
  submitBtnText.textContent = 'Initialize';
}

function openEditModal(id) {
  const agent = agents.find(a => a.id === id);
  if (agent) {
    inputId.value = agent.id;
    inputName.value = agent.name;
    inputModel.value = agent.model;
    inputRole.value = agent.role;
    
    modalTitle.textContent = 'Reconfigure Agent';
    submitBtnText.textContent = 'Update';
    openModal();
  }
}

function deleteAgent(id) {
  // Add a visual effect before removing
  const btn = document.querySelector(`.delete-btn[data-id="${id}"]`);
  const card = btn.closest('.agent-card');
  card.style.transform = 'scale(0.8)';
  card.style.opacity = '0';
  
  setTimeout(() => {
    agents = agents.filter(a => a.id !== id);
    renderAgents(searchInput.value);
  }, 300);
}

// Event Listeners
openModalBtn.addEventListener('click', () => {
  inputId.value = '';
  form.reset();
  openModal();
});
closeModalBtn.addEventListener('click', closeModal);
cancelModalBtn.addEventListener('click', closeModal);

modal.addEventListener('click', (e) => {
  if (e.target === modal) closeModal();
});

searchInput.addEventListener('input', (e) => {
  renderAgents(e.target.value);
});

form.addEventListener('submit', (e) => {
  e.preventDefault();
  
  const id = inputId.value;
  const name = inputName.value;
  const model = inputModel.value;
  const role = inputRole.value;

  if (id) {
    // Edit
    const index = agents.findIndex(a => a.id == id);
    if (index !== -1) {
      agents[index] = { ...agents[index], name, model, role };
    }
  } else {
    // Add
    const randomIcon = icons[Math.floor(Math.random() * icons.length)];
    agents.push({
      id: nextId++,
      name,
      model,
      role,
      status: 'online', // default to online for new
      icon: randomIcon
    });
  }

  closeModal();
  renderAgents(searchInput.value);
});

// Initial Render
renderAgents();
