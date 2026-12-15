import type { ApiRequest, ApiResponse, Operation } from './contract/index.ts'

export type OperationCall<K extends Operation> = (request: ApiRequest<K>, signal?: AbortSignal) => Promise<ApiResponse<K>>
type Methods<K extends Operation> = { [P in K]: OperationCall<P> }
type BindOperation = <K extends Operation>(operation: K) => OperationCall<K>

export interface AuthApi extends Methods<'getMe'> {}
export interface StudiesApi extends Methods<'listStudies' | 'createStudy' | 'getStudy' | 'patchStudy' | 'deleteStudy'> {}
export interface EvidenceApi extends Methods<'createSource' | 'listSources' | 'deleteSource' | 'getSourceChunk' | 'listClaims' | 'getClaim'> {}
export interface PlansApi extends Methods<'approveRun'> {}
export interface RunsApi extends Methods<'createRun' | 'listRuns' | 'getRun' | 'cancelRun' | 'replayRun' | 'streamRunEvents'> {}
export interface PersonasApi extends Methods<'listPanel' | 'getPanelStats' | 'listPanelResponses' | 'createInterview' | 'createInterviewTurn'> {}
export interface BriefsApi extends Methods<'getBrief' | 'getBriefMarkdown'> {}
export interface AboutApi extends Methods<'getAbout'> {}
export interface OperationsApi extends Methods<'getHealth' | 'getReadiness'> {}

export interface Api {
  auth: AuthApi
  studies: StudiesApi
  evidence: EvidenceApi
  plans: PlansApi
  runs: RunsApi
  personas: PersonasApi
  briefs: BriefsApi
  about: AboutApi
  operations: OperationsApi
}

export function bindApi(bind: BindOperation): Api {
  return {
    auth: { getMe: bind('getMe') },
    studies: {
      listStudies: bind('listStudies'), createStudy: bind('createStudy'), getStudy: bind('getStudy'),
      patchStudy: bind('patchStudy'), deleteStudy: bind('deleteStudy'),
    },
    evidence: {
      createSource: bind('createSource'), listSources: bind('listSources'), deleteSource: bind('deleteSource'),
      getSourceChunk: bind('getSourceChunk'), listClaims: bind('listClaims'), getClaim: bind('getClaim'),
    },
    plans: { approveRun: bind('approveRun') },
    runs: {
      createRun: bind('createRun'), listRuns: bind('listRuns'), getRun: bind('getRun'),
      cancelRun: bind('cancelRun'), replayRun: bind('replayRun'), streamRunEvents: bind('streamRunEvents'),
    },
    personas: {
      listPanel: bind('listPanel'), getPanelStats: bind('getPanelStats'), listPanelResponses: bind('listPanelResponses'),
      createInterview: bind('createInterview'), createInterviewTurn: bind('createInterviewTurn'),
    },
    briefs: { getBrief: bind('getBrief'), getBriefMarkdown: bind('getBriefMarkdown') },
    about: { getAbout: bind('getAbout') },
    operations: { getHealth: bind('getHealth'), getReadiness: bind('getReadiness') },
  }
}
