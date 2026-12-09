"""Importable workspace jobs. Native quantum objects stay in the worker process."""
from dataclasses import asdict
import shutil

import numpy as np


def default_experiment():
    from math import pi
    from xscript.physics.experiments import ExperimentDefinition, ExperimentStage
    from xscript.runtime.backends.qutip import QuantumRepresentation
    rep = QuantumRepresentation(('atom-1',), (('g', 'e'),), 'qubit-rotating')
    stages = (
        ExperimentStage('First pulse', 'two_level', 0.25e-6, rep,
                        resources={'model': 'Drive'}, num_steps=100),
        ExperimentStage('Wait', 'two_level', 2e-6, rep,
                        inputs={'rabi_rad_s': 0.0, 'detuning_rad_s': 0.0}, num_steps=100),
        ExperimentStage('Second pulse', 'two_level', 0.25e-6, rep,
                        resources={'model': 'Drive'}, num_steps=100),
    )
    definition = ExperimentDefinition({'Drive': {'rabi_rad_s': 2*pi*1e6,
                                               'detuning_rad_s': 0.0}}, stages)
    initial = {'representation': asdict(rep), 'time_s': 0.0, 'kind': 'ket',
               'state': [[1.0], [0.0]]}
    return definition, initial


def _checkpoint(data):
    import qutip as qt
    from xscript.runtime.backends.qutip import QuantumCheckpoint, QuantumRepresentation
    rep = QuantumRepresentation(**data['representation'])
    if data['kind'] not in ('ket', 'density_matrix'):
        raise ValueError('Initial state kind must be ket or density_matrix')
    dims = list(rep.dimensions)
    state = qt.Qobj(np.asarray(data['state'], dtype=complex),
                   dims=[dims, [1]*len(dims) if data['kind'] == 'ket' else dims])
    return QuantumCheckpoint(state, data['time_s'], rep)


def _initial_data(checkpoint):
    state = checkpoint.state
    return {'representation': asdict(checkpoint.representation), 'time_s': checkpoint.time_s,
            'kind': 'ket' if state.isket else 'density_matrix', 'state': state.full().tolist()}


def _view(run, directory):
    stages = []
    for stage, result, checkpoint in zip(run.definition.stages, run.results, run.checkpoints):
        prep = result.metadata['preparation']['state']
        if isinstance(prep, dict):
            from scipy.sparse import csr_matrix
            prep = csr_matrix((prep['data'], prep['indices'], prep['indptr']),
                              shape=prep['shape']).toarray()
        stages.append({'step_id': stage.step_id, 'time': result.hist_time,
                       'series': result.quantity_history, 'input': np.asarray(prep),
                       'output': checkpoint.state.full(), 'metadata': result.metadata,
                       'representation': asdict(checkpoint.representation)})
    return {'directory': str(directory), 'run_id': run.run_id,
            'definition': run.definition.to_dict(), 'initial': _initial_data(run.initial),
            'stages': stages, 'reused_stages': run.reused_stages}


def workspace_job(job, request):
    from xscript.physics.experiments import (
        ExperimentDefinition, run_experiment, resume_experiment,
        save_experiment_run, load_experiment_run, compare_experiments,
    )
    job.raise_if_cancelled()
    action = request['action']
    if action == 'run':
        definition = ExperimentDefinition.from_dict(request['definition'])
        initial = _checkpoint(request['initial'])
        reference = load_experiment_run(request['reference']) if request.get('reference') else None
        prefix = []
        if reference is not None and request.get('reuse'):
            stale = reference.stale_stages(definition, initial=initial)
            for stage in definition.stages:
                if stage.step_id in stale:
                    break
                prefix.append(stage.step_id)
        callbacks = {'on_progress': job.report_progress, 'should_cancel': job.cancel_requested}
        if prefix:
            run = resume_experiment(reference, definition, after_step=prefix[-1], **callbacks)
        else:
            run = run_experiment(definition, initial,
                                 parent_run_id=reference.run_id if reference else None, **callbacks)
        job.raise_if_cancelled()
        save_experiment_run(run, request['directory'])
        return {'action': action, 'view': _view(run, request['directory'])}
    if action == 'open':
        run = load_experiment_run(request['directory'])
        # Work from our own snapshot; later changes to the opened folder cannot alter a reference.
        save_experiment_run(run, request['cache'])
        return {'action': action, 'view': _view(run, request['cache'])}
    if action == 'save':
        load_experiment_run(request['source'])
        shutil.copytree(request['source'], request['directory'])
        return {'action': action, 'directory': request['directory']}
    if action == 'compare':
        reference = load_experiment_run(request['reference'])
        candidate = load_experiment_run(request['candidate'])
        result = compare_experiments(reference, candidate, step_id=request['step_id'],
                                     observables=request.get('observables'),
                                     allow_different_inputs=request.get('allow_different_inputs', False))
        return {'action': action, 'comparison': result}
    raise ValueError('Unknown workspace action')
