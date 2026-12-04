import { useEffect, useRef, useState, useCallback, useMemo } from 'react';
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import TaskList from '@tiptap/extension-task-list';
import TaskItem from '@tiptap/extension-task-item';
import Link from '@tiptap/extension-link';
import {
  Bold,
  Italic,
  Heading1,
  Heading2,
  Heading3,
  List,
  ListOrdered,
  CheckSquare,
  Quote,
  Code,
  Link2,
  Save,
  AlertTriangle,
  RefreshCw,
} from 'lucide-react';
import { notebooksApi } from '../api/notebooks';
import { knowledgeApi } from '../api/knowledge';
import { resolveInitialContent } from '../utils/tiptapContent';
import { VoiceDictationControls } from './VoiceDictationControls';

const SLASH_COMMANDS = [
  {
    id: 'h1',
    command: '/h1',
    label: 'Heading 1',
    run: (editor) => editor.chain().focus().toggleHeading({ level: 1 }).run(),
  },
  {
    id: 'bullet',
    command: '/bullet',
    label: 'Bullet list',
    run: (editor) => editor.chain().focus().toggleBulletList().run(),
  },
  {
    id: 'numbered',
    command: '/numbered',
    label: 'Numbered list',
    run: (editor) => editor.chain().focus().toggleOrderedList().run(),
  },
  {
    id: 'todo',
    command: '/todo',
    label: 'Checklist',
    run: (editor) => editor.chain().focus().toggleTaskList().run(),
  },
  {
    id: 'quote',
    command: '/quote',
    label: 'Quote',
    run: (editor) => editor.chain().focus().toggleBlockquote().run(),
  },
  {
    id: 'code',
    command: '/code',
    label: 'Code block',
    run: (editor) => editor.chain().focus().toggleCodeBlock().run(),
  },
];

const AUTOSAVE_DEBOUNCE_MS = 1500;
const IDLE_COMMIT_MS = 60000;

function extractConflictPayload(err) {
  if (err?.response?.status !== 409) return null;
  const data = err.response?.data;
  const detail = data?.detail && typeof data.detail === 'object' ? data.detail : data;
  if (!detail) return null;
  return {
    latestVersionNumber: detail.latest_version_number ?? null,
    latestVersionId: detail.latest_version_id ?? null,
  };
}

export function PageEditor({
  workspaceId,
  item,
  draft = null,
  isEditor = false,
  onVersionSaved,
  onReloadLatest,
}) {
  const rootId = item?.root_item_id || item?.id;
  const initial = useMemo(() => resolveInitialContent({ item, draft }), [item, draft]);

  const [baseVersionNumber, setBaseVersionNumber] = useState(item?.version_number || 1);
  const [saveStatus, setSaveStatus] = useState(initial.source === 'draft' ? 'Draft saved' : 'Saved');
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(initial.source === 'draft');
  const [conflict, setConflict] = useState(null);
  const [slashQuery, setSlashQuery] = useState(null);

  // Monotonic sequence counters so stale responses never overwrite newer local state
  const editSeqRef = useRef(0);
  const requestSeqRef = useRef(0);
  const debounceTimerRef = useRef(null);
  const idleTimerRef = useRef(null);
  const baseVersionRef = useRef(baseVersionNumber);
  useEffect(() => {
    baseVersionRef.current = baseVersionNumber;
  }, [baseVersionNumber]);

  const filteredSlashCommands = useMemo(() => {
    if (slashQuery === null) return [];
    const q = slashQuery.toLowerCase();
    return SLASH_COMMANDS.filter(
      (c) => c.command.includes(q) || c.label.toLowerCase().includes(q.replace('/', ''))
    );
  }, [slashQuery]);

  const clearTimers = useCallback(() => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    if (idleTimerRef.current) {
      clearTimeout(idleTimerRef.current);
      idleTimerRef.current = null;
    }
  }, []);

  const persistDraft = useCallback(
    async (docJson, capturedEditSeq) => {
      if (!workspaceId || !rootId || !isEditor) return;
      const reqSeq = ++requestSeqRef.current;
      setSaveStatus('Saving…');
      try {
        await notebooksApi.putDraft(workspaceId, rootId, {
          content_json: docJson,
          base_version_number: baseVersionRef.current,
        });
        if (reqSeq !== requestSeqRef.current || capturedEditSeq !== editSeqRef.current) {
          return;
        }
        setSaveStatus('Draft saved');
        setHasUnsavedChanges(true);
      } catch (err) {
        if (reqSeq !== requestSeqRef.current) return;
        console.error('Draft autosave failed:', err);
        setSaveStatus('Error — retry');
      }
    },
    [workspaceId, rootId, isEditor]
  );

  const commitVersion = useCallback(
    async (editorInstance, overrideBaseVersion = null) => {
      if (!workspaceId || !rootId || !isEditor || !editorInstance) return;
      clearTimers();
      const docJson = editorInstance.getJSON();
      const capturedEditSeq = editSeqRef.current;
      const reqSeq = ++requestSeqRef.current;
      const versionToUse = overrideBaseVersion ?? baseVersionRef.current;

      setSaveStatus('Saving…');
      try {
        const saved = await notebooksApi.savePageVersion(workspaceId, rootId, {
          content_json: docJson,
          base_version_number: versionToUse,
        });
        if (reqSeq !== requestSeqRef.current) return;
        if (saved?.version_number) {
          setBaseVersionNumber(saved.version_number);
          baseVersionRef.current = saved.version_number;
        }
        setConflict(null);
        if (capturedEditSeq === editSeqRef.current) {
          setHasUnsavedChanges(false);
          setSaveStatus('Saved');
        }
        onVersionSaved?.(saved);
      } catch (err) {
        if (reqSeq !== requestSeqRef.current) return;
        const conflictInfo = extractConflictPayload(err);
        if (conflictInfo) {
          setConflict(conflictInfo);
          setSaveStatus('Error — retry');
          return;
        }
        console.error('Version commit failed:', err);
        setSaveStatus('Error — retry');
      }
    },
    [workspaceId, rootId, isEditor, clearTimers, onVersionSaved]
  );

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3], HTMLAttributes: { dir: 'auto' } },
        paragraph: { HTMLAttributes: { dir: 'auto' } },
        blockquote: { HTMLAttributes: { dir: 'auto' } },
        listItem: { HTMLAttributes: { dir: 'auto' } },
        codeBlock: { HTMLAttributes: { dir: 'auto' } },
        link: false,
      }),
      TaskList,
      TaskItem.configure({
        nested: true,
        HTMLAttributes: { dir: 'auto' },
      }),
      Link.configure({
        openOnClick: !isEditor,
        HTMLAttributes: {
          rel: 'noopener noreferrer nofollow',
          class: 'text-blue-600 underline',
        },
      }),
    ],
    content: initial.doc,
    editable: Boolean(isEditor),
    editorProps: {
      attributes: {
        dir: 'auto',
        class:
          'prose max-w-none min-h-[220px] focus:outline-none text-slate-800 leading-relaxed',
        'data-testid': 'page-editor-content',
      },
    },
    onUpdate: ({ editor: ed }) => {
      if (!isEditor) return;
      const nextEditSeq = ++editSeqRef.current;
      setHasUnsavedChanges(true);

      // Detect slash command token at cursor in current textblock
      try {
        const { $from } = ed.state.selection;
        const textBefore = $from.parent.textBetween(0, $from.parentOffset, '\n', '\0');
        const match = textBefore.match(/(?:^|\s)(\/[a-z0-9]*)$/i);
        setSlashQuery(match ? match[1] : null);
      } catch {
        setSlashQuery(null);
      }

      clearTimers();
      const jsonSnapshot = ed.getJSON();
      debounceTimerRef.current = setTimeout(() => {
        persistDraft(jsonSnapshot, nextEditSeq);
      }, AUTOSAVE_DEBOUNCE_MS);
      idleTimerRef.current = setTimeout(() => {
        commitVersion(ed);
      }, IDLE_COMMIT_MS);
    },
  });

  // Keep editor editable flag in sync with viewer/editor role
  useEffect(() => {
    if (editor) {
      editor.setEditable(Boolean(isEditor));
    }
  }, [isEditor, editor]);

  // Ctrl+S / Cmd+S shortcut for version commit
  useEffect(() => {
    if (!isEditor || !editor) return undefined;
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        commitVersion(editor);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isEditor, editor, commitVersion]);

  // Warn on browser/tab leave only if unsaved
  useEffect(() => {
    if (!isEditor || !hasUnsavedChanges) return undefined;
    const handleBeforeUnload = (e) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [isEditor, hasUnsavedChanges]);

  // Clear timers on unmount
  useEffect(() => () => clearTimers(), [clearTimers]);

  const applySlashCommand = (cmd) => {
    if (!editor) return;
    try {
      const { $from } = editor.state.selection;
      const textBefore = $from.parent.textBetween(0, $from.parentOffset, '\n', '\0');
      const match = textBefore.match(/(?:^|\s)(\/[a-z0-9]*)$/i);
      if (match) {
        const from = $from.pos - match[1].length;
        editor.chain().focus().deleteRange({ from, to: $from.pos }).run();
      }
    } catch {
      // Fall through to running the command directly
    }
    cmd.run(editor);
    setSlashQuery(null);
  };

  const handleSetLink = () => {
    if (!editor) return;
    const previousUrl = editor.getAttributes('link').href || '';
    const url = window.prompt('Enter link URL (http/https/mailto):', previousUrl);
    if (url === null) return;
    if (url.trim() === '') {
      editor.chain().focus().extendMarkRange('link').unsetLink().run();
      return;
    }
    editor.chain().focus().extendMarkRange('link').setLink({ href: url.trim() }).run();
  };

  const handleReloadLatest = async () => {
    if (!workspaceId || !rootId) return;
    try {
      const latest = await knowledgeApi.getLatest(workspaceId, rootId);
      const resolved = resolveInitialContent({ item: latest, draft: null });
      clearTimers();
      editSeqRef.current += 1;
      setBaseVersionNumber(latest.version_number || 1);
      baseVersionRef.current = latest.version_number || 1;
      setConflict(null);
      setHasUnsavedChanges(false);
      setSaveStatus('Saved');
      if (editor) {
        editor.commands.setContent(resolved.doc, { emitUpdate: false });
      }
      onReloadLatest?.(latest);
    } catch (err) {
      console.error('Reload latest failed:', err);
      setSaveStatus('Error — retry');
    }
  };

  const handleSaveMineAsNewVersion = () => {
    if (!editor || !conflict?.latestVersionNumber) return;
    commitVersion(editor, conflict.latestVersionNumber);
  };

  const handleRetry = () => {
    if (!editor) return;
    persistDraft(editor.getJSON(), editSeqRef.current);
  };

  return (
    <div className="space-y-3" data-testid="page-editor">
      {isEditor && (
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200">
          <div className="flex flex-wrap items-center gap-1" role="toolbar" aria-label="Formatting">
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleBold().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('bold') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Bold"
            >
              <Bold className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleItalic().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('italic') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Italic"
            >
              <Italic className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleHeading({ level: 1 }).run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('heading', { level: 1 }) ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Heading 1"
            >
              <Heading1 className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleHeading({ level: 2 }).run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('heading', { level: 2 }) ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Heading 2"
            >
              <Heading2 className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleHeading({ level: 3 }).run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('heading', { level: 3 }) ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Heading 3"
            >
              <Heading3 className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleBulletList().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('bulletList') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Bullet list"
            >
              <List className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleOrderedList().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('orderedList') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Numbered list"
            >
              <ListOrdered className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleTaskList().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('taskList') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Checklist"
            >
              <CheckSquare className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleBlockquote().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('blockquote') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Quote"
            >
              <Quote className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => editor?.chain().focus().toggleCodeBlock().run()}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('codeBlock') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Code block"
            >
              <Code className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={handleSetLink}
              className={`p-1.5 rounded hover:bg-slate-100 ${
                editor?.isActive('link') ? 'bg-slate-200 text-slate-900' : 'text-slate-600'
              }`}
              title="Link"
            >
              <Link2 className="w-4 h-4" />
            </button>
            <VoiceDictationControls
              onFinalTranscript={(text) => {
                if (!editor) return;
                editor.chain().focus().insertContent(`${text.trim()} `).run();
              }}
            />
          </div>

          <div className="flex items-center gap-2">
            <span
              data-testid="editor-save-status"
              className={`text-xs font-medium ${
                saveStatus.startsWith('Error')
                  ? 'text-rose-600'
                  : saveStatus === 'Saving…'
                    ? 'text-amber-600'
                    : 'text-slate-500'
              }`}
            >
              {saveStatus}
            </span>
            {saveStatus === 'Error — retry' && (
              <button
                type="button"
                onClick={handleRetry}
                className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
              >
                <RefreshCw className="w-3 h-3" /> Retry
              </button>
            )}
            <button
              type="button"
              onClick={() => commitVersion(editor)}
              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-md bg-blue-600 hover:bg-blue-700 text-white"
              title="Save Version (Ctrl+S)"
            >
              <Save className="w-3.5 h-3.5" /> Save Version
            </button>
          </div>
        </div>
      )}

      {conflict && (
        <div
          role="alert"
          data-testid="editor-conflict-banner"
          className="p-3 rounded-lg bg-amber-50 border border-amber-300 text-amber-900 text-xs flex flex-wrap items-center justify-between gap-2"
        >
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>
              A newer version (v{conflict.latestVersionNumber}) was saved elsewhere. Choose how to resolve:
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleReloadLatest}
              className="px-2.5 py-1 rounded border border-amber-400 bg-white hover:bg-amber-100 font-medium"
            >
              Reload latest
            </button>
            <button
              type="button"
              onClick={handleSaveMineAsNewVersion}
              className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white font-medium"
            >
              Save mine as new version
            </button>
          </div>
        </div>
      )}

      {isEditor && slashQuery !== null && filteredSlashCommands.length > 0 && (
        <div
          role="menu"
          data-testid="slash-command-menu"
          className="w-56 rounded-lg border border-slate-200 bg-white shadow-lg p-1 space-y-0.5"
        >
          {filteredSlashCommands.map((cmd) => (
            <button
              key={cmd.id}
              type="button"
              role="menuitem"
              onClick={() => applySlashCommand(cmd)}
              className="w-full flex items-center justify-between px-2.5 py-1.5 text-left text-xs rounded hover:bg-slate-100 text-slate-700"
            >
              <span className="font-medium">{cmd.label}</span>
              <span className="text-slate-400 font-mono">{cmd.command}</span>
            </button>
          ))}
        </div>
      )}

      <div
        className={`rounded-lg ${
          isEditor ? 'border border-slate-200 p-4 bg-white' : ''
        }`}
      >
        <EditorContent editor={editor} />
      </div>
    </div>
  );
}
