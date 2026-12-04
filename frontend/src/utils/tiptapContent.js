/**
 * Pure helpers to convert legacy plain-text note content into TipTap JSON
 * and resolve initial editor content in the P3 load order:
 *   1. Author's draft (if newer than the latest version)
 *   2. Latest version's content_json
 *   3. Legacy plain `content` converted line-by-line
 */

const textNode = (text) => (text ? [{ type: 'text', text }] : []);

export function plainTextToTipTapDoc(plainText) {
  const raw = typeof plainText === 'string' ? plainText : '';
  if (!raw.trim()) {
    return { type: 'doc', content: [{ type: 'paragraph' }] };
  }

  const lines = raw.split(/\r?\n/);
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced code block
    if (line.startsWith('```')) {
      const lang = line.slice(3).trim() || null;
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith('```')) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length && lines[i].startsWith('```')) {
        i += 1;
      }
      blocks.push({
        type: 'codeBlock',
        attrs: lang ? { language: lang } : undefined,
        content: textNode(codeLines.join('\n')),
      });
      continue;
    }

    // Headings H1-H3
    const headingMatch = line.match(/^(#{1,3})\s+(.*)$/);
    if (headingMatch) {
      blocks.push({
        type: 'heading',
        attrs: { level: headingMatch[1].length },
        content: textNode(headingMatch[2]),
      });
      i += 1;
      continue;
    }

    // Checklist items: "- [ ] ..." or "- [x] ..."
    if (/^-\s+\[( |x|X)\]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^-\s+\[( |x|X)\]\s+/.test(lines[i])) {
        const m = lines[i].match(/^-\s+\[( |x|X)\]\s+(.*)$/);
        const checked = m[1].toLowerCase() === 'x';
        items.push({
          type: 'taskItem',
          attrs: { checked },
          content: [{ type: 'paragraph', content: textNode(m[2]) }],
        });
        i += 1;
      }
      blocks.push({ type: 'taskList', content: items });
      continue;
    }

    // Bullet list: "- ..." or "* ..."
    if (/^[-*]\s+/.test(line)) {
      const items = [];
      while (
        i < lines.length &&
        /^[-*]\s+/.test(lines[i]) &&
        !/^-\s+\[( |x|X)\]\s+/.test(lines[i])
      ) {
        const text = lines[i].replace(/^[-*]\s+/, '');
        items.push({
          type: 'listItem',
          content: [{ type: 'paragraph', content: textNode(text) }],
        });
        i += 1;
      }
      blocks.push({ type: 'bulletList', content: items });
      continue;
    }

    // Ordered list: "1. ..."
    if (/^\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i])) {
        const text = lines[i].replace(/^\d+\.\s+/, '');
        items.push({
          type: 'listItem',
          content: [{ type: 'paragraph', content: textNode(text) }],
        });
        i += 1;
      }
      blocks.push({ type: 'orderedList', content: items });
      continue;
    }

    // Blockquote: "> ..."
    if (line.startsWith('> ')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].startsWith('> ')) {
        quoteLines.push(lines[i].slice(2));
        i += 1;
      }
      blocks.push({
        type: 'blockquote',
        content: [{ type: 'paragraph', content: textNode(quoteLines.join('\n')) }],
      });
      continue;
    }

    // Blank line -> skip unless doc would be empty
    if (!line.trim()) {
      i += 1;
      continue;
    }

    // Plain paragraph
    blocks.push({
      type: 'paragraph',
      content: textNode(line),
    });
    i += 1;
  }

  return {
    type: 'doc',
    content: blocks.length > 0 ? blocks : [{ type: 'paragraph' }],
  };
}

export function isDraftNewerThanItem(draft, item) {
  if (!draft || !draft.content_json) return false;
  if (!item) return true;
  if (draft.updated_at && item.created_at) {
    const draftTime = Date.parse(draft.updated_at);
    const itemTime = Date.parse(item.created_at);
    if (!Number.isNaN(draftTime) && !Number.isNaN(itemTime)) {
      return draftTime > itemTime;
    }
  }
  return (draft.base_version_number || 0) >= (item.version_number || 1);
}

export function resolveInitialContent({ item, draft }) {
  if (isDraftNewerThanItem(draft, item)) {
    return { doc: draft.content_json, source: 'draft' };
  }
  if (item?.content_json && typeof item.content_json === 'object') {
    return { doc: item.content_json, source: 'content_json' };
  }
  return { doc: plainTextToTipTapDoc(item?.content || ''), source: 'legacy_plain' };
}
