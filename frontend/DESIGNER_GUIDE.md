# Designer & Developer Guide: Safe UI Customization

You are free to completely redesign the **Look & Feel** of Maddy (Colors, Layout, CSS, Animations, HTML Structure).

However, to ensure the app continues to function with the Backend, you **MUST PRESERVE** the following integration points.

## ⚠️ CRITICAL: DO NOT CHANGE

### 1. API Endpoints (URLs)
Do not change the paths in your `fetch` calls. These map strictly to the Python backend.
- `GET /api/v1/chat/sessions`
- `POST /api/v1/chat/session`
- `GET /api/v1/chat/history/${sessionId}`
- `POST /api/v1/chat`
- `POST /api/v1/upload`
- `GET /api/v1/upload/documents`

### 2. Request Data (What you send)
The backend expects these exact specific JSON keys.

**Sending a Message:**
```javascript
body: JSON.stringify({
  // ❌ Do not rename these keys
  message: inputValue,
  include_history: true,
  session_id: currentSessionId
})
```

**Uploading a File:**
```javascript
const formData = new FormData();
// ❌ Do not rename 'file'
formData.append('file', file);
```

### 3. Response Data (What you receive)
The backend returns data with these specific property names.

- `data.session_id` (The ID of the chat)
- `data.answer` (The text reply from the AI)
- `data.sources` (Array of citations)
- `data.documents` (List of uploaded files)
- `data.messages` (Chat history array)

## ✅ SAFE TO CHANGE

- **CSS / Styling**: Change any class names, colors, fonts, or layout grids.
- **Component Structure**: You can break `App.jsx` into smaller components (e.g., `<Sidebar />`, `<ChatArea />`).
- **Animations**: Feel free to add Framer Motion or simple CSS transitions.
- **Icons**: You can swap Lucide icons for any other library.
- **Text**: "Maddy", "Intelligence Suite", placeholders, and labels can be changed.
