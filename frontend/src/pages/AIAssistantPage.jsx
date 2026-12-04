import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bot,
  Send,
  Sparkles,
  BookOpen,
  AlertCircle,
  CheckCircle,
  ShieldAlert,
  FileText,
  ThumbsUp,
  ThumbsDown,
  Flag,
} from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { aiApi } from '../api/ai';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';
import { VoiceDictationControls } from '../components/VoiceDictationControls';

export function AIAssistantPage() {
  const { activeWorkspace } = useWorkspace();
  const [question, setQuestion] = useState('');
  const [scopeType, setScopeType] = useState('workspace');
  const [scopeTag, setScopeTag] = useState('');
  const [scopeId, setScopeId] = useState('');
  const [asOf, setAsOf] = useState('');
  const [response, setResponse] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [feedbackStatus, setFeedbackStatus] = useState(null);

  const sampleQuestions = [
    'What database engine is selected for the MVP and why?',
    'What is our strategy for immutable version history?',
    'How are team workspace access boundaries enforced?',
  ];

  const handleAsk = async (e, forcedQuestion) => {
    if (e) e.preventDefault();
    const q = forcedQuestion || question;
    if (!q.trim() || !activeWorkspace) return;

    setIsLoading(true);
    setError(null);
    setResponse(null);
    setFeedbackStatus(null);

    try {
      const options = {};
      if (scopeType && scopeType !== 'workspace') options.scope_type = scopeType;
      if ((scopeType === 'tag' || scopeType === 'notebook') && scopeTag.trim()) {
        options.scope_tag = scopeTag.trim();
      }
      if ((scopeType === 'note' || scopeType === 'decision') && scopeId.trim()) {
        options.scope_id = scopeId.trim();
      }
      if (asOf) {
        options.as_of = new Date(asOf).toISOString();
      }
      const data =
        Object.keys(options).length > 0
          ? await aiApi.ask(activeWorkspace.id, q.trim(), options)
          : await aiApi.ask(activeWorkspace.id, q.trim());
      setResponse(data);
      if (forcedQuestion) setQuestion(forcedQuestion);
    } catch (err) {
      console.error('AI Query failed:', err);
      // Controlled error handling
      const detail = err.response?.data?.detail || err.message || 'AI assistant request failed';
      setError(detail);
    } finally {
      setIsLoading(false);
    }
  };

  const handleFeedback = async (rating, unsupportedClaim = false) => {
    if (!activeWorkspace || !response?.interaction_id) return;
    try {
      await aiApi.submitFeedback(activeWorkspace.id, response.interaction_id, {
        rating,
        unsupported_claim: unsupportedClaim,
        notes: unsupportedClaim ? 'User reported unsupported claim' : '',
      });
      setFeedbackStatus(
        unsupportedClaim ? 'Unsupported claim reported.' : `Feedback (${rating}) recorded.`
      );
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to submit feedback');
    }
  };

  if (!activeWorkspace) {
    return (
      <div className="p-8">
        <Alert type="warning" message="Select an active workspace to use the AI Knowledge Assistant." />
      </div>
    );
  }

  return (
    <div className="p-6 md:p-8 max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex items-start gap-4">
        <div className="w-12 h-12 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
          <Bot className="w-6 h-6" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-slate-900">AI Knowledge Assistant</h1>
          <p className="text-sm text-slate-500 mt-1">
            Ask questions strictly grounded in <span className="font-semibold text-slate-800">{activeWorkspace.name}</span>. Answers cite authentic records from your workspace; questions without supporting evidence produce an explicit insufficient-evidence response.
          </p>
        </div>
      </div>

      {/* Query Form */}
      <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-4">
        <form onSubmit={(e) => handleAsk(e)} className="space-y-3">
          <label className="block text-sm font-semibold text-slate-800">
            Ask a question about this workspace:
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
            <select
              aria-label="AI scope"
              value={scopeType}
              onChange={(e) => setScopeType(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-200 bg-white"
            >
              <option value="workspace">Scope: Whole Workspace</option>
              <option value="note">Scope: Specific Note</option>
              <option value="tag">Scope: Tag / Notebook</option>
              <option value="decision">Scope: Specific Decision</option>
            </select>
            {(scopeType === 'tag' || scopeType === 'notebook') && (
              <input
                type="text"
                aria-label="Scope tag"
                value={scopeTag}
                onChange={(e) => setScopeTag(e.target.value)}
                placeholder="Enter tag name..."
                className="px-3 py-2 rounded-lg border border-slate-200"
              />
            )}
            {(scopeType === 'note' || scopeType === 'decision') && (
              <input
                type="text"
                aria-label="Scope record ID"
                value={scopeId}
                onChange={(e) => setScopeId(e.target.value)}
                placeholder={`Enter ${scopeType} UUID...`}
                className="px-3 py-2 rounded-lg border border-slate-200 font-mono"
              />
            )}
            <input
              type="datetime-local"
              aria-label="As-of time cutoff"
              value={asOf}
              onChange={(e) => setAsOf(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-200"
            />
          </div>
          <div className="relative">
            <textarea
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. What database persistence layer was chosen for this project?"
              className="w-full p-3.5 pr-28 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 font-sans"
              onKeyDown={(e) => {
                if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                  handleAsk(e);
                }
              }}
            />
            <div className="flex items-center justify-end gap-2 mt-2">
              <VoiceDictationControls
                onFinalTranscript={(text) =>
                  setQuestion((prev) => (prev ? `${prev.trimEnd()} ${text.trim()}` : text.trim()))
                }
              />
              <button
                type="submit"
                disabled={isLoading || !question.trim()}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50 shadow-sm"
              >
                <Send className="w-4 h-4" />
                Ask AI
              </button>
            </div>
          </div>
        </form>

        {/* Suggested Queries */}
        <div className="flex flex-wrap items-center gap-2 pt-2 text-xs">
          <span className="text-slate-400 font-medium">Try asking:</span>
          {sampleQuestions.map((sq, i) => (
            <button
              key={i}
              type="button"
              onClick={(e) => handleAsk(e, sq)}
              className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-600 transition border border-slate-200"
            >
              {sq}
            </button>
          ))}
        </div>
      </div>

      {/* Controlled Error State */}
      {error && (
        <Alert
          type="error"
          title="AI Provider Controlled Error"
          message={error}
          onClose={() => setError(null)}
        />
      )}

      {/* Loading state */}
      {isLoading && <LoadingSpinner text="Retrieving workspace evidence and generating answer..." />}

      {/* AI Answer & Evidence Output */}
      {response && (
        <div className="space-y-6">
          {/* Insufficient Evidence Warning Banner */}
          {(!response.has_sufficient_evidence ||
            response.answer?.toLowerCase().includes('insufficient evidence')) && (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 flex items-start gap-3 text-amber-900">
              <AlertCircle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <h4 className="font-semibold text-sm">Insufficient Evidence Found</h4>
                <p className="text-xs text-amber-800 mt-0.5">
                  The active workspace knowledge does not contain sufficient verified records to substantiate a factual answer. The AI will not fabricate ungrounded claims.
                </p>
              </div>
            </div>
          )}

          {/* Generated Answer Card */}
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-indigo-600" />
                <h2 className="text-base font-semibold text-slate-900">Generated Answer</h2>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <Badge variant={response.has_sufficient_evidence ? 'success' : 'warning'}>
                  {response.has_sufficient_evidence ? 'Evidence Supported' : 'Insufficient Evidence'}
                </Badge>
                {response.validated_sources && response.has_sufficient_evidence && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                    <CheckCircle className="w-3.5 h-3.5" /> Validated sources
                  </span>
                )}
                {response.model_used && (
                  <span className="text-xs text-slate-400 font-mono">[{response.model_used}]</span>
                )}
              </div>
            </div>

            <div className="prose max-w-none text-slate-800 whitespace-pre-wrap leading-relaxed text-sm bg-slate-50/50 p-4 rounded-lg border border-slate-100">
              {response.answer}
            </div>

            {response.interaction_id && (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs">
                <div className="flex items-center gap-2">
                  <span className="text-slate-500">Rate answer:</span>
                  <button
                    type="button"
                    onClick={() => handleFeedback('up', false)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 hover:bg-emerald-50 text-slate-700"
                    aria-label="Thumbs up"
                  >
                    <ThumbsUp className="w-3.5 h-3.5" /> Helpful
                  </button>
                  <button
                    type="button"
                    onClick={() => handleFeedback('down', false)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 hover:bg-rose-50 text-slate-700"
                    aria-label="Thumbs down"
                  >
                    <ThumbsDown className="w-3.5 h-3.5" /> Not helpful
                  </button>
                  <button
                    type="button"
                    onClick={() => handleFeedback('down', true)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800"
                  >
                    <Flag className="w-3.5 h-3.5" /> Report unsupported claim
                  </button>
                </div>
                {feedbackStatus && <span className="text-emerald-700 font-medium">{feedbackStatus}</span>}
              </div>
            )}
          </div>

          {/* Citations & Evidence Provenance */}
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <BookOpen className="w-5 h-5 text-blue-600" />
                <h2 className="text-base font-semibold text-slate-900">
                  Retrieved Citations ({response.citations?.length || 0})
                </h2>
              </div>
              <span className="text-xs text-slate-400">Strictly isolated to {activeWorkspace.name}</span>
            </div>

            {(!response.citations || response.citations.length === 0) ? (
              <p className="text-sm text-slate-400 py-4 text-center">
                No citations retrieved for this question.
              </p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {response.citations.map((c, i) => (
                  <div
                    key={c.id || i}
                    className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/50 hover:bg-slate-50 transition space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        to={
                          c.item_type === 'decision' || c.entity_type === 'decision_record'
                            ? `/decisions/${c.id}`
                            : `/knowledge/${c.id}`
                        }
                        className="text-sm font-semibold text-blue-600 hover:underline flex items-center gap-1.5"
                      >
                        <FileText className="w-4 h-4 text-slate-400 shrink-0" />
                        {c.title}
                      </Link>
                      <span className="text-xs text-slate-400 font-mono shrink-0">
                        v{c.version_number || 1}
                      </span>
                    </div>
                    {c.snippet && (
                      <p className="text-xs text-slate-600 line-clamp-3 italic bg-white p-2 rounded border border-slate-100">
                        "{c.snippet}"
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
