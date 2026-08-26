import re

with open('src/components/workspace/QueryBar.tsx', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update Props Interface
text = re.sub(
    r'(executionModeOptions\?:\s*Array<[^>]+>;)',
    r'\1\n    accessScopeOptions?: Array<{ label: string; value: string; description?: string }>;\n    memoryScopeOptions?: Array<{ label: string; value: string; description?: string }>;\n    accessScope?: string;\n    memoryScope?: string;',
    text,
)
text = re.sub(
    r'(onChangeExecutionMode\?:\s*\(mode: string\) => void;)',
    r'\1\n    onChangeAccessScope?: (scope: string) => void;\n    onChangeMemoryScope?: (scope: string) => void;',
    text,
)

# 2. Update Default Props destructuring
text = re.sub(
    r'(executionModeOptions = \[\],)',
    r'\1\n    accessScopeOptions = [],\n    memoryScopeOptions = [],\n    accessScope,\n    memoryScope,',
    text,
)
text = re.sub(
    r'(onChangeExecutionMode,)',
    r'\1\n    onChangeAccessScope,\n    onChangeMemoryScope,',
    text,
)

insert_block = """

            {accessScopeOptions.length > 0 && (
              <label className="query-toolbar-field query-toolbar-field--access">
                <span className="query-toolbar-label">Access</span>
                <SearchableDropdown
                  aria-label={`${inputId}-access-scope`}
                  className="query-inline-select query-inline-select--compact"
                  onValueChange={(value) => onChangeAccessScope?.(value)}
                  value={accessScope ?? accessScopeOptions[0]?.value}
                  options={accessScopeOptions.map((opt) => ({
                    label: opt.label,
                    value: opt.value,
                    description: opt.description,
                  }))}
                  searchPlaceholder="Search..."
                  placeholder="Scope"
                  preferUpward={true}
                  showSearch={false}
                />
              </label>
            )}

            {memoryScopeOptions.length > 0 && (
              <label className="query-toolbar-field query-toolbar-field--memory">
                <span className="query-toolbar-label">Memory</span>
                <SearchableDropdown
                  aria-label={`${inputId}-memory-scope`}
                  className="query-inline-select query-inline-select--compact"
                  onValueChange={(value) => onChangeMemoryScope?.(value)}
                  value={memoryScope ?? memoryScopeOptions[0]?.value}
                  options={memoryScopeOptions.map((opt) => ({
                    label: opt.label,
                    value: opt.value,
                    description: opt.description,
                  }))}
                  searchPlaceholder="Search..."
                  placeholder="Memory"
                  preferUpward={true}
                  showSearch={false}
                />
              </label>
            )}
"""

pattern = r'(searchPlaceholder="Search levels\.\.\."\s*\n\s*placeholder="Level"\s*\n\s*preferUpward=\{true\}\s*\n\s*showSearch=\{false\}\s*\n\s*/>\s*\n\s*</label>)'
text = re.sub(pattern, r'\1' + insert_block.replace('\\', '\\\\'), text)

with open('src/components/workspace/QueryBar.tsx', 'w', encoding='utf-8') as f:
    f.write(text)
