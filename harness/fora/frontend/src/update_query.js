/* eslint-disable @typescript-eslint/no-require-imports */
const fs = require('fs');
const file = 'c:/Users/jeshw/Downloads/dev/Forge/dev/frontend/src/components/workspace/QueryBar.tsx';
let content = fs.readFileSync(file, 'utf8');

// Add auto-scroll logic into QueryBar
const useEffectHook = `  useEffect(() => {
    if (showSuggestions) {
      const activeEl = document.querySelector('.query-cmd-chip--active');
      if (activeEl) {
        activeEl.scrollIntoView({ block: 'nearest' });
      }
    }
  }, [selectedIndex, showSuggestions]);

  const applySuggestion = useCallback((option: SuggestionOption) => {`;

content = content.replace('  const applySuggestion = useCallback((option: SuggestionOption) => {', useEffectHook);

fs.writeFileSync(file, content);
console.log('Done updating QueryBar');
