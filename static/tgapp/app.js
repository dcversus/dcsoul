// 🎮 DC Maidbot Game Creator - Webapp JavaScript
// Event emitter and Telegram Web Apps SDK integration

class GameCreatorApp {
    constructor() {
        this.telegram = null;
        this.isAuthenticated = false;
        this.authToken = null;
        this.userData = null;
        this.apiBaseUrl = window.location.origin + '/api/webapp';
        this.sessionId = this.generateSessionId();

        this.init();
    }

    generateSessionId() {
        return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }

    async init() {
        console.log('🚀 Initializing DC Maidbot Game Creator...');

        // Initialize Telegram Web App
        this.initTelegram();

        // Set up event listeners
        this.setupEventListeners();

        // Check for stored auth token
        this.checkStoredAuth();

        // Send page load event
        this.emitEvent('page_load', {
            user_agent: navigator.userAgent,
            screen_resolution: `${screen.width}x${screen.height}`,
            language: navigator.language,
            timestamp: Date.now()
        });

        console.log('✅ App initialized successfully!');
    }

    initTelegram() {
        // Initialize Telegram Web App if available
        if (window.Telegram && window.Telegram.WebApp) {
            this.telegram = window.Telegram.WebApp;
            this.telegram.ready();
            this.telegram.expand();

            console.log('📱 Telegram Web App initialized');

            // Set theme colors
            this.telegram.setHeaderColor('#FF6B9D');
            this.telegram.setBackgroundColor('#F8F9FA');

            // Enable haptic feedback
            this.telegram.enableClosingConfirmation();

            // Update status
            this.updateStatus('connection', '📱 Telegram connected');

            // Get user info if available
            if (this.telegram.initDataUnsafe && this.telegram.initDataUnsafe.user) {
                const user = this.telegram.initDataUnsafe.user;
                this.updateStatus('user', `👤 ${user.first_name}`);
                console.log('👤 Telegram user:', user);
            }
        } else {
            console.warn('⚠️ Telegram Web App not available, running in standalone mode');
            this.updateStatus('connection', '🌐 Standalone mode');
            this.updateStatus('user', '👤 Demo User');
        }
    }

    setupEventListeners() {
        // Authentication
        const unlockBtn = document.getElementById('unlock-btn');
        const tokenInput = document.getElementById('token-input');

        if (unlockBtn) {
            unlockBtn.addEventListener('click', () => this.handleAuth());
        }

        if (tokenInput) {
            tokenInput.addEventListener('keypress', (e) => {
                if (e.key === 'Enter') {
                    this.handleAuth();
                }
            });
        }

        // Game buttons
        document.querySelectorAll('[data-action]').forEach(button => {
            button.addEventListener('click', (e) => {
                const action = e.target.dataset.action;
                this.handleGameAction(action);
            });
        });

        // File editor
        const loadFileBtn = document.getElementById('load-file-btn');
        const saveFileBtn = document.getElementById('save-file-btn');

        if (loadFileBtn) {
            loadFileBtn.addEventListener('click', () => this.loadFile());
        }

        if (saveFileBtn) {
            saveFileBtn.addEventListener('click', () => this.saveFile());
        }

        // Links
        const docsLink = document.getElementById('docs-link');
        const siteLink = document.getElementById('site-link');

        if (docsLink) {
            docsLink.addEventListener('click', (e) => {
                e.preventDefault();
                this.openLink('https://docs.dcmaidbot.com');
            });
        }

        if (siteLink) {
            siteLink.addEventListener('click', (e) => {
                e.preventDefault();
                this.openLink('https://dcmaidbot.com');
            });
        }
    }

    async handleAuth() {
        const tokenInput = document.getElementById('token-input');
        const token = tokenInput.value.trim();
        const errorDiv = document.getElementById('auth-error');

        if (!token) {
            this.showError('auth-error', '🔑 Please enter a token!');
            return;
        }

        this.showLoading(true);

        try {
            // Send authentication event
            await this.emitEvent('auth_attempt', {
                token: token.substring(0, 8) + '...' // Only send prefix for security
            });

            // Validate token with server
            const response = await this.apiCall('/auth', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ token })
            });

            if (response.success) {
                this.authToken = token;
                this.isAuthenticated = true;
                this.userData = response.user_data;
                localStorage.setItem('authToken', token);

                // Hide auth section, show workshop
                this.showSection('workshop-section');
                this.hideSection('auth-section');

                // Update user status
                if (response.user_data) {
                    this.updateStatus('user', `👤 ${response.user_data.username || response.user_data.first_name}`);
                }

                // Send successful auth event
                await this.emitEvent('auth_success', {
                    user_id: response.user_data?.user_id,
                    is_admin: response.is_admin,
                    timestamp: Date.now()
                });

                this.hapticFeedback('success');
                console.log('🔐 Authentication successful!');

                // If admin, show admin features
                if (response.is_admin) {
                    this.showAdminFeatures();
                }

            } else {
                throw new Error(response.error || 'Authentication failed');
            }

        } catch (error) {
            console.error('❌ Authentication failed:', error);
            this.showError('auth-error', `😔 ${error.message || 'That key doesn\'t work! Try again!'}`);
            this.hapticFeedback('error');

            // Send failed auth event
            await this.emitEvent('auth_failed', {
                error: error.message,
                timestamp: Date.now()
            });

        } finally {
            this.showLoading(false);
        }
    }

    async handleGameAction(action) {
        console.log(`🎮 Game action: ${action}`);

        this.hapticFeedback('light');

        // Emit event for the action
        await this.emitEvent('game_action', {
            action: action,
            timestamp: Date.now(),
            user_agent: navigator.userAgent
        });

        // Handle specific actions
        switch (action) {
            case 'domik_tool':
                this.toggleFileEditor();
                break;

            case 'create_quiz':
                this.showFileEditor('games/new_quiz.json', this.getQuizTemplate());
                break;

            case 'create_story':
                this.showFileEditor('games/new_story.json', this.getStoryTemplate());
                break;

            case 'create_puzzle':
                this.showFileEditor('games/new_puzzle.json', this.getPuzzleTemplate());
                break;

            case 'create_adventure':
                this.showFileEditor('games/new_adventure.json', this.getAdventureTemplate());
                break;

            case 'test_game':
                this.testCurrentGame();
                break;

            case 'list_files':
                this.listFiles();
                break;

            case 'create_folder':
                this.createFolder();
                break;

            case 'show_help':
                this.showHelp();
                break;

            case 'open_docs':
                this.openLink('https://docs.dcmaidbot.com');
                break;

            default:
                console.log(`Unknown action: ${action}`);
        }
    }

    toggleFileEditor() {
        const editor = document.getElementById('file-editor');
        editor.classList.toggle('hidden');

        if (!editor.classList.contains('hidden')) {
            editor.classList.add('fade-in');
        }
    }

    showFileEditor(path, content = '') {
        const editor = document.getElementById('file-editor');
        const pathInput = document.getElementById('file-path');
        const contentArea = document.getElementById('file-content');

        pathInput.value = path;
        contentArea.value = content;
        editor.classList.remove('hidden');
        editor.classList.add('fade-in');

        // Focus the content area
        setTimeout(() => contentArea.focus(), 100);
    }

    async loadFile() {
        const pathInput = document.getElementById('file-path');
        const contentArea = document.getElementById('file-content');
        const statusDiv = document.getElementById('file-status');
        const path = pathInput.value.trim();

        if (!path) {
            this.showStatus('file-status', 'error', '📂 Please enter a file path!');
            return;
        }

        this.showLoading(true);

        try {
            // Emit file load event
            await this.emitEvent('file_load_attempt', { path });

            const response = await this.apiCall('/domik', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Webapp-Token': this.authToken
                },
                body: JSON.stringify({
                    action: 'read_file',
                    path: path
                })
            });

            if (response.success) {
                contentArea.value = response.content;
                this.showStatus('file-status', 'success', `✅ File loaded: ${path}`);

                // Emit successful load event
                await this.emitEvent('file_loaded', {
                    path,
                    size: response.content.length,
                    timestamp: Date.now()
                });

                this.hapticFeedback('success');

            } else {
                throw new Error(response.error || 'Failed to load file');
            }

        } catch (error) {
            console.error('❌ File load failed:', error);
            this.showStatus('file-status', 'error', `❌ Failed to load: ${error.message}`);
            this.hapticFeedback('error');

            // Send failed load event
            await this.emitEvent('file_load_failed', {
                path,
                error: error.message,
                timestamp: Date.now()
            });

        } finally {
            this.showLoading(false);
        }
    }

    async saveFile() {
        const pathInput = document.getElementById('file-path');
        const contentArea = document.getElementById('file-content');
        const path = pathInput.value.trim();
        const content = contentArea.value;

        if (!path) {
            this.showStatus('file-status', 'error', '📂 Please enter a file path!');
            return;
        }

        if (!content) {
            this.showStatus('file-status', 'error', '📝 Nothing to save!');
            return;
        }

        this.showLoading(true);

        try {
            // Emit file save event
            await this.emitEvent('file_save_attempt', { path, size: content.length });

            const response = await this.apiCall('/domik', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Webapp-Token': this.authToken
                },
                body: JSON.stringify({
                    action: 'write_file',
                    path: path,
                    content: content
                })
            });

            if (response.success) {
                this.showStatus('file-status', 'success', `✅ File saved: ${path}`);

                // Emit successful save event
                await this.emitEvent('file_saved', {
                    path,
                    size: content.length,
                    timestamp: Date.now()
                });

                this.hapticFeedback('success');

            } else {
                throw new Error(response.error || 'Failed to save file');
            }

        } catch (error) {
            console.error('❌ File save failed:', error);
            this.showStatus('file-status', 'error', `❌ Failed to save: ${error.message}`);
            this.hapticFeedback('error');

            // Send failed save event
            await this.emitEvent('file_save_failed', {
                path,
                error: error.message,
                timestamp: Date.now()
            });

        } finally {
            this.showLoading(false);
        }
    }

    async listFiles() {
        this.showLoading(true);

        try {
            const response = await this.apiCall('/domik', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Webapp-Token': this.authToken
                },
                body: JSON.stringify({
                    action: 'list_files',
                    path: '/'
                })
            });

            if (response.success) {
                console.log('📁 Available files:', response.files);
                alert(`📁 Available files:\n\n${response.files.join('\n')}`);
            } else {
                throw new Error(response.error || 'Failed to list files');
            }

        } catch (error) {
            console.error('❌ List files failed:', error);
            alert(`❌ Failed to list files: ${error.message}`);
        } finally {
            this.showLoading(false);
        }
    }

    createFolder() {
        const folderName = prompt('📁 Enter folder name:');
        if (folderName) {
            alert(`📁 Folder "${folderName}" would be created here. (Feature not yet implemented)`);
        }
    }

    showHelp() {
        alert(`🎮 DC Maidbot Game Creator - Help\n\n` +
              `🔐 Authentication: Use your admin token to access the workshop\n` +
              `📝 File Editor: Create and edit game files\n` +
              `🎯 Game Templates: Start with quiz, story, puzzle, or adventure templates\n` +
              `💾 Save Changes: Always save your work\n` +
              `📚 Documentation: Visit docs.dcmaidbot.com for detailed guides\n\n` +
              `Need help? Contact the bot admin!`);
    }

    testCurrentGame() {
        const pathInput = document.getElementById('file-path');
        const path = pathInput.value.trim();

        if (!path) {
            alert('🎮 Please load or create a game file first!');
            return;
        }

        alert(`🎮 Test mode for "${path}" would start here.\n\nThis feature will run your game in a test environment to check for errors.`);
    }

    showAdminFeatures() {
        console.log('👑 Admin features enabled');
        // Could show additional admin-only UI elements here
    }

    // Game templates
    getQuizTemplate() {
        return JSON.stringify({
            "type": "quiz",
            "title": "My Quiz Game",
            "description": "A fun quiz game",
            "questions": [
                {
                    "question": "What is 2 + 2?",
                    "options": ["3", "4", "5", "6"],
                    "correct": 1,
                    "points": 10
                }
            ],
            "settings": {
                "time_limit": 30,
                "show_answers": true
            }
        }, null, 2);
    }

    getStoryTemplate() {
        return JSON.stringify({
            "type": "story",
            "title": "My Adventure Story",
            "description": "An interactive story",
            "start_scene": "intro",
            "scenes": {
                "intro": {
                    "text": "You are at the beginning of an adventure...",
                    "choices": [
                        {"text": "Go left", "next": "left_path"},
                        {"text": "Go right", "next": "right_path"}
                    ]
                }
            }
        }, null, 2);
    }

    getPuzzleTemplate() {
        return JSON.stringify({
            "type": "puzzle",
            "title": "My Puzzle Game",
            "description": "A fun puzzle challenge",
            "puzzles": [
                {
                    "id": 1,
                    "type": "matching",
                    "question": "Match the pairs",
                    "pairs": [
                        {"item": "A", "match": "1"},
                        {"item": "B", "match": "2"}
                    ]
                }
            ]
        }, null, 2);
    }

    getAdventureTemplate() {
        return JSON.stringify({
            "type": "adventure",
            "title": "My Adventure Game",
            "description": "An exciting adventure",
            "player": {
                "name": "Hero",
                "health": 100,
                "inventory": []
            },
            "world": {
                "start_location": "forest_entrance",
                "locations": {
                    "forest_entrance": {
                        "description": "You stand at the entrance to a mysterious forest.",
                        "exits": ["north", "east"]
                    }
                }
            }
        }, null, 2);
    }

    // Utility functions
    async apiCall(endpoint, options = {}) {
        const url = this.apiBaseUrl + endpoint;

        try {
            const response = await fetch(url, {
                ...options,
                headers: {
                    'Content-Type': 'application/json',
                    ...options.headers
                }
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || `HTTP ${response.status}`);
            }

            return data;

        } catch (error) {
            console.error(`❌ API call failed: ${endpoint}`, error);
            throw error;
        }
    }

    async emitEvent(eventType, data = {}) {
        if (!this.authToken) {
            console.warn('⚠️ Cannot emit event: not authenticated');
            return;
        }

        try {
            const event = {
                id: this.generateEventId(),
                type: eventType,
                timestamp: Date.now(),
                user_id: this.userData?.user_id || 0,
                session_id: this.sessionId,
                data: data,
                metadata: {
                    user_agent: navigator.userAgent,
                    platform: this.telegram ? 'telegram' : 'web'
                }
            };

            // Batch events to send them efficiently
            this.pendingEvents = this.pendingEvents || [];
            this.pendingEvents.push(event);

            // Send events immediately or batch them
            if (this.pendingEvents.length >= 5 || eventType === 'page_unload') {
                await this.sendBatchedEvents();
            } else {
                // Schedule batch sending if not already scheduled
                if (!this.eventBatchTimer) {
                    this.eventBatchTimer = setTimeout(() => {
                        this.sendBatchedEvents();
                    }, 1000);
                }
            }

        } catch (error) {
            console.error('❌ Event emission failed:', error);
        }
    }

    async sendBatchedEvents() {
        if (!this.pendingEvents || this.pendingEvents.length === 0) {
            return;
        }

        const eventsToSend = [...this.pendingEvents];
        this.pendingEvents = [];

        if (this.eventBatchTimer) {
            clearTimeout(this.eventBatchTimer);
            this.eventBatchTimer = null;
        }

        try {
            await this.apiCall('/events', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Webapp-Token': this.authToken
                },
                body: JSON.stringify({
                    token: this.authToken,
                    events: eventsToSend
                })
            });

            console.log(`✅ Sent ${eventsToSend.length} events`);

        } catch (error) {
            console.error('❌ Failed to send events:', error);
            // Re-add events to pending list for retry
            this.pendingEvents = [...eventsToSend, ...(this.pendingEvents || [])];
        }
    }

    generateEventId() {
        return 'event_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    }

    checkStoredAuth() {
        const storedToken = localStorage.getItem('authToken');
        if (storedToken) {
            console.log('🔑 Found stored token, validating...');
            this.authToken = storedToken;
            this.validateStoredToken();
        }
    }

    async validateStoredToken() {
        try {
            const response = await this.apiCall('/auth', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ token: this.authToken })
            });

            if (response.success) {
                this.isAuthenticated = true;
                this.userData = response.user_data;
                this.showSection('workshop-section');
                this.hideSection('auth-section');
                this.updateStatus('user', `👤 ${response.user_data?.username || response.user_data?.first_name}`);

                if (response.is_admin) {
                    this.showAdminFeatures();
                }

                console.log('✅ Stored token is valid');
            } else {
                localStorage.removeItem('authToken');
                console.log('❌ Stored token was invalid');
            }

        } catch (error) {
            localStorage.removeItem('authToken');
            console.log('❌ Failed to validate stored token:', error);
        }
    }

    showSection(sectionId) {
        const section = document.getElementById(sectionId);
        if (section) {
            section.classList.remove('hidden');
            section.classList.add('fade-in');
        }
    }

    hideSection(sectionId) {
        const section = document.getElementById(sectionId);
        if (section) {
            section.classList.add('hidden');
        }
    }

    showError(elementId, message) {
        const errorDiv = document.getElementById(elementId);
        if (errorDiv) {
            errorDiv.textContent = message;
            errorDiv.classList.remove('hidden');
            errorDiv.classList.add('fade-in');

            setTimeout(() => {
                errorDiv.classList.add('hidden');
            }, 5000);
        }
    }

    showStatus(elementId, type, message) {
        const statusDiv = document.getElementById(elementId);
        if (statusDiv) {
            statusDiv.textContent = message;
            statusDiv.className = `status-message ${type} fade-in`;

            setTimeout(() => {
                statusDiv.className = 'status-message';
            }, 3000);
        }
    }

    showLoading(show) {
        const overlay = document.getElementById('loading-overlay');
        if (overlay) {
            if (show) {
                overlay.classList.remove('hidden');
            } else {
                overlay.classList.add('hidden');
            }
        }
    }

    updateStatus(type, message) {
        const elementId = type === 'connection' ? 'connection-status' : 'user-status';
        const element = document.getElementById(elementId);
        if (element) {
            element.textContent = message;
        }
    }

    hapticFeedback(type) {
        if (this.telegram && this.telegram.HapticFeedback) {
            try {
                switch (type) {
                    case 'light':
                        this.telegram.HapticFeedback.impactOccurred('light');
                        break;
                    case 'medium':
                        this.telegram.HapticFeedback.impactOccurred('medium');
                        break;
                    case 'heavy':
                        this.telegram.HapticFeedback.impactOccurred('heavy');
                        break;
                    case 'success':
                        this.telegram.HapticFeedback.notificationOccurred('success');
                        break;
                    case 'error':
                        this.telegram.HapticFeedback.notificationOccurred('error');
                        break;
                    case 'warning':
                        this.telegram.HapticFeedback.notificationOccurred('warning');
                        break;
                }
            } catch (error) {
                console.warn('⚠️ Haptic feedback failed:', error);
            }
        }
    }

    openLink(url) {
        if (this.telegram && this.telegram.openLink) {
            this.telegram.openLink(url);
        } else {
            window.open(url, '_blank');
        }
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.gameApp = new GameCreatorApp();
});

// Handle page unload
window.addEventListener('beforeunload', () => {
    if (window.gameApp && window.gameApp.isAuthenticated) {
        window.gameApp.emitEvent('page_unload', {
            session_duration: Date.now() - (window.gameApp.sessionStartTime || Date.now())
        });

        // Send any pending events
        if (window.gameApp.pendingEvents && window.gameApp.pendingEvents.length > 0) {
            navigator.sendBeacon(
                window.gameApp.apiBaseUrl + '/events',
                JSON.stringify({
                    token: window.gameApp.authToken,
                    events: window.gameApp.pendingEvents
                })
            );
        }
    }
});
