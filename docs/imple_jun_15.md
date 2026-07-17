# Build Phase 6 - Next.js Chat Frontend

This plan outlines the architecture and tasks for Phase 6 to build a premium, minimalist "ChatGPT-style" chat interface for the Legislative Intelligence Platform. The design focuses on readability, clear citation presentation, and maintaining a trustworthy visual language using Next.js and pure CSS Modules.

## User Review Required

> [!WARNING]  
> The Next.js initialization command will clear any existing contents in the `frontend` directory if there are conflicting files. Since the `frontend/` directory currently contains an empty `src/app` structure, I will initialize the Next.js app in the `frontend/` directory.

## Open Questions

> [!NOTE]
>
> 1. Should we use the App Router or Pages Router for Next.js? (I will assume App Router as per Next.js 14 defaults).Yes use app router
> 2. Are there any specific logo or branding elements you'd like in the sidebar, or should we keep it completely minimal with just a "LegAi" text logo? just make it minimal with Legislative Ai as the name

## Proposed Changes

---

### Frontend Framework Initialization

We will use the standard `npx create-next-app` to set up the Next.js project.

#### [NEW] `frontend/package.json`

- Initialize Next.js with TypeScript and ESLint, omitting Tailwind CSS to strictly adhere to pure CSS constraints.
- Dependencies: `lucide-react` for minimalist SVG icons, `react-markdown` for rendering LLM markdown responses.

### Global Styling (Pure CSS)

#### [MODIFY] `frontend/src/app/globals.css`

- Establish the strict, minimalist color palette defined in the `legai-frontend.md` workflow.
- Define light/dark mode CSS variables (`--bg-color`, `--text-primary`, `--accent-color`).
- Add utility animations like `pulse` for the loading state and `fadeIn` for message rendering.

### Next.js App Routing & Layout

#### [MODIFY] `frontend/src/app/layout.tsx`

- Setup global HTML body styles, linking to the `Inter` font.
- Provide the basic structure to wrap the main application.

#### [MODIFY] `frontend/src/app/page.tsx`

- **State Management**: Implement the `messages` array holding objects with `{ role, content, citations, verified }` attributes.
- **API Integration**: Integrate with the backend POST `/v1/qa` endpoint, translating the backend JSON contract directly into the chat UI state.
- Will wrap the main `ChatLayout` and provide state down to child components.

### UI Components

#### [NEW] `frontend/src/components/ChatLayout.tsx`

- The main UI wrapper handling the 100vh layout. It will include a left sidebar (for history) and the right main chat window.

#### [NEW] `frontend/src/components/MessageList.tsx`

- A scrollable container holding all conversation messages. Implements smooth auto-scroll to the bottom when new messages arrive.

#### [NEW] `frontend/src/components/MessageBubble.tsx`

- Renders individual messages.
  - User messages: right-aligned, subtle background.
  - Assistant messages: full-width, slightly different background.
- Employs `react-markdown` to render the LLM responses.
- **Verification UI**: If the backend returns `verified: false`, the bubble will display a prominent red warning banner stating citations could not be verified against the legal text.

#### [NEW] `frontend/src/components/CitationBadge.tsx`

- Renders inline citations as clickable superscript tags (e.g., `[1]`).
- Clicking the badge will display the source legal text (either in a modal or side drawer).

#### [NEW] `frontend/src/components/ChatInput.tsx`

- A sticky text area fixed to the bottom of the screen.
- Includes auto-resize logic as the user types long legal questions.
- A send button and loading "pulse" indicator while waiting for the LLM response.

## Verification Plan

### Automated Tests

- N/A for initial UI setup.

### Manual Verification

1. I will boot the Next.js development server locally and verify that the UI renders correctly.
2. We will test sending a mock message to verify the layout, citation badges, and verification warning UI.
3. Once the layout is confirmed, we can test connecting it to the actual backend pipeline.
