const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');
const ts = require('typescript');
const { QueryClient, QueryObserver } = require('@tanstack/react-query');

// Capture the real hook's options without mounting the entire application.
function teamOptions(fetchTeam) {
  const source = readFileSync(path.join(__dirname, '../src/lib/queries.ts'), 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    exports,
    require(name) {
      if (name === 'react') return {};
      if (name === '@tanstack/react-query') return { useQuery: (options) => options };
      if (name === '@/lib/api') return { fetchTeam };
      throw new Error(`Unexpected import: ${name}`);
    },
  });
  return exports.useTeam();
}

for (const users of [[], [{ id: 1, email: 'employee@example.com' }]]) {
  test(`team page to Expenses preserves the users array (${users.length} users)`, async () => {
    const client = new QueryClient();
    const response = { users, invites: [{ id: 2 }] };
    const fetchTeam = async () => response;
    try {
      await client.fetchQuery({ queryKey: ['team'], queryFn: fetchTeam });
      const observer = new QueryObserver(client, teamOptions(fetchTeam));
      assert.deepEqual(observer.getCurrentResult().data.map((u) => u.id), users.map((u) => u.id));
      assert.deepEqual(client.getQueryData(['team']), response);
      observer.destroy();
    } finally {
      client.clear();
    }
  });
}

test('Expenses first, then team page, retains users and invitations after refetch', async () => {
  const client = new QueryClient();
  let response = { users: [{ id: 1 }], invites: [{ id: 2 }] };
  const fetchTeam = async () => response;
  const observer = new QueryObserver(client, teamOptions(fetchTeam));
  try {
    assert.deepEqual((await observer.refetch()).data, response.users);
    assert.deepEqual(client.getQueryData(['team']), response);
    response = { users: [{ id: 3 }], invites: [] };
    assert.deepEqual((await observer.refetch()).data, response.users);
    assert.deepEqual(await client.fetchQuery({ queryKey: ['team'], queryFn: fetchTeam }), response);
    assert.deepEqual(observer.getCurrentResult().data, response.users);
  } finally {
    observer.destroy();
    client.clear();
  }
});
