class PipelineError(Exception):
    pass


class ValidationError(PipelineError):
    pass


class ModelCallError(PipelineError):
    pass
