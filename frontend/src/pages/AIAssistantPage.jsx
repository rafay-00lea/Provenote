import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Send, Sparkles, BookOpen, AlertCircle, CheckCircle, ShieldAlert, FileText } from 'lucide-react';
import { useWorkspace } from '../context/WorkspaceContext';
import { aiApi } from '../api/ai';
import { LoadingSpinner } from '../components/Loading';
import { Alert } from '../components/Alert';
import { Badge } from '../components/Badge';

export function AIAssistantPage() {
  const { activeWorkspace } = useWorkspace();
  const [question, setQuestion] = useState('');
  const [response, setResponse] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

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

    try {
      const data = await aiApi.ask(activeWorkspace.id, q.trim());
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
            <button
              type="submit"
              disabled={isLoading || !question.trim()}
              className="absolute right-3 bottom-3 inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium transition disabled:opacity-50 shadow-sm"
            >
              <Send className="w-4 h-4" />
              Ask AI
            </button>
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
              <div className="flex items-center gap-2">
                <Badge variant={response.has_sufficient_evidence ? 'success' : 'warning'}>
                  {response.has_sufficient_evidence ? 'Evidence Supported' : 'Insufficient Evidence'}
                </Badge>
                {response.model_used && (
                  <span className="text-xs text-slate-400 font-mono">[{response.model_used}]</span>
                )}
              </div>
            </div>

            <div className="prose max-w-none text-slate-800 whitespace-pre-wrap leading-relaxed text-sm bg-slate-50/50 p-4 rounded-lg border border-slate-100">
              {response.answer}
            </div>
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
                        to={c.item_type === 'decision' ? `/decisions/${c.id}` : `/knowledge/${c.id}`}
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
