import assert from 'node:assert/strict'
import { test } from 'node:test'

import { auditText, retentionLabel } from './audit.ts'

test('textos de auditoría', () => {
  assert.equal(auditText({ verb: 'member_role_changed', target: 'Ana', data: { from: 'member', to: 'guest' } }), 'cambió el rol de Ana: de integrante a invitado')
  assert.equal(auditText({ verb: 'project_deleted', target: 'Depósito', data: { tasks: 3 } }), 'eliminó el proyecto «Depósito» (3 tareas)')
  assert.equal(auditText({ verb: 'org_updated', target: 'X', data: { changes: { retention_days: { from: null, to: 365 } } } }), 'cambió la retención de datos a 1 año')
  assert.equal(retentionLabel(null), 'Sin límite')
  assert.equal(retentionLabel(730), '2 años')
})
