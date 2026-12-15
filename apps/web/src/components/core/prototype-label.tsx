import { useI18n } from '../../hooks'
import { useSession } from '../../session/context'
import { Chip } from '../ui'

/**
 * PrototypeDataLabel marks the screen as running on seeded sample data.
 *
 * It lives in a module of its own so that the app shell can render it without
 * importing the claim components, whose detail dialog pulls Radix Dialog and
 * a second copy of react-dom into the marketing route's critical path.
 */
export function PrototypeDataLabel({ className }: { className?: string }) {
  const session = useSession()
  const { t } = useI18n()
  if (session.mode !== 'mock') return null
  return <Chip tone="synthetic" className={className}>{t('prototype.label')}</Chip>
}
