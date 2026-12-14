import { useRef, useState, type FormEvent } from 'react'
import { SourceUrlSchema, type Source, type Study } from '../api/contract'
import { useCreateSource, useDeleteSource, useListSources } from '../api/hooks'
import { Dialog } from '../components/core'
import { Tabs } from '../components/core/controls'
import { RequestFailure } from '../components/integration'
import { Button, Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { studyCard, studyInput } from './study-layout'

export function StudySources({ id, writable }: { id: Study['id']; writable: boolean }) {
  const { t } = useI18n()
  const [cursor, setCursor] = useState<string>()
  const sourceQuery = useListSources({ path: { id }, query: { cursor } }, { pollPending: true })
  const add = useCreateSource()
  const remove = useDeleteSource()
  const [validation, setValidation] = useState<'study.sourceUrlError' | 'study.sourceFileError'>()
  const busy = useRef(false)

  async function submit(event: FormEvent<HTMLFormElement>, kind: 'URL' | 'FILE') {
    event.preventDefault()
    if (!writable || busy.current) return
    const form = event.currentTarget
    const field = new FormData(form).get('source')
    const data = kind === 'URL'
      ? SourceUrlSchema.safeParse({ kind, uri: typeof field === 'string' ? field.trim() : '' }).data
      : field instanceof File && field.size > 0 && field.size <= 10 * 1024 * 1024 && /\.(pdf|txt|md)$/i.test(field.name)
        ? { kind, file: field } : undefined
    setValidation(data ? undefined : kind === 'URL' ? 'study.sourceUrlError' : 'study.sourceFileError')
    if (!data) return
    busy.current = true
    remove.reset()
    try {
      await add.mutateAsync({ path: { id }, body: data })
      setCursor(undefined)
      form.reset()
    } catch {
      // The mutation retains the localized error and the form retains the input.
    } finally {
      busy.current = false
    }
  }

  async function removeSource(source: Source) {
    if (!writable || busy.current) return
    busy.current = true
    add.reset()
    try {
      await remove.mutateAsync({ path: { id: source.id } })
      setCursor(undefined)
    } catch {
      // Keep the row visible when removal fails.
    } finally {
      busy.current = false
    }
  }

  const inputs = (['URL', 'FILE'] as const).map(kind => {
    const label = t(kind === 'URL' ? 'study.sourceUrl' : 'study.sourceFile')
    return { value: kind, label, content: <form className="space-y-3" noValidate onSubmit={event => void submit(event, kind)}>
      <label className="block space-y-1 text-14 font-semibold">
        <span>{label}</span>
        {kind === 'URL' ? <input className={studyInput} type="url" name="source" required />
          : <input className={studyInput} type="file" name="source" accept=".pdf,.txt,.md" required />}
      </label>
      <Button type="submit" variant="secondary" disabled={add.isPending || remove.isPending}>{t('study.sourceAdd')}</Button>
    </form> }
  })
  return <section className={`${studyCard} space-y-4`}>
    <h2 className="text-22 font-semibold">{t('study.sourceTitle')}</h2>
    {writable && <><p className="text-14 text-ink-2">{t('study.sourceHelp')}</p>
      <Tabs label={t('study.sourceTitle')} tabs={inputs} onValueChange={() => { setValidation(undefined); add.reset() }} /></>}
    {validation && <p role="alert" className="text-14 text-alarm">{t(validation)}</p>}
    {add.error != null && <RequestFailure error={add.error} />}
    {sourceQuery.error != null && <RequestFailure error={sourceQuery.error} retry={() => void sourceQuery.refetch()} />}
    {sourceQuery.isPending && <p role="status" className="text-14 text-ink-2">{t('auth.loading')}</p>}
    {sourceQuery.data?.items.length === 0 && <p className="text-14 text-ink-2">{t('study.sourceEmpty')}</p>}
    {!!sourceQuery.data?.items.length && <ul className="divide-y divide-border">
      {sourceQuery.data.items.map(source => <li key={source.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
        <span className="min-w-0 break-all text-14">{source.title || source.uri}</span>
        <Chip tone={source.status === 'FAILED' ? 'alarm' : source.status === 'READY' ? 'evidence' : 'assumption'}>{t(`study.source.${source.status}`)}</Chip>
        {writable && <Dialog title={t('study.sourceRemove')} description={t('study.sourceRemoveHelp')}
          trigger={<Button variant="ghost" aria-label={`${t('study.sourceRemove')} · ${source.title || source.uri}`}>{t('study.sourceRemove')}</Button>}>
          {remove.error != null && <RequestFailure error={remove.error} />}
          <Button variant="secondary" disabled={add.isPending || remove.isPending} onClick={() => void removeSource(source)}>{t('study.sourceRemove')}</Button>
        </Dialog>}
      </li>)}
    </ul>}
    {cursor && <Button variant="ghost" onClick={() => setCursor(undefined)}>{t('study.firstPage')}</Button>}
    {sourceQuery.data?.next_cursor && <Button variant="secondary" onClick={() => setCursor(sourceQuery.data?.next_cursor ?? undefined)}>{t('studies.loadMore')}</Button>}
  </section>
}
