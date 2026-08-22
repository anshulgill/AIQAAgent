import { useState, useEffect } from 'react';
import { listJourneys, createJourney, deleteJourney } from '../api/client';
import type { Journey, JourneyStep } from '../types';

const IconTrash = () => (
  <svg width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
    <polyline points="3 6 5 6 21 6" /><path d="M19 6l-1 14H6L5 6" /><path d="M10 11v6M14 11v6" /><path d="M9 6V4h6v2" />
  </svg>
);
const IconPlus = () => (
  <svg width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);
const IconSave = () => (
  <svg width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
    <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><polyline points="17 21 17 13 7 13 7 21" /><polyline points="7 3 7 8 15 8" />
  </svg>
);

export function JourneyBuilderPanel() {
  const [journeys, setJourneys] = useState<Journey[]>([]);
  const [loading, setLoading] = useState(false);
  const [name, setName] = useState('');
  const [steps, setSteps] = useState<JourneyStep[]>([
    { action: 'goto', value: '' }
  ]);

  const loadJourneys = async () => {
    try {
      const data = await listJourneys();
      setJourneys(data);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    loadJourneys();
  }, []);

  const handleAddStep = () => {
    setSteps([...steps, { action: 'click', selector: '' }]);
  };

  const handleUpdateStep = (index: number, updates: Partial<JourneyStep>) => {
    const newSteps = [...steps];
    newSteps[index] = { ...newSteps[index], ...updates };
    setSteps(newSteps);
  };

  const handleRemoveStep = (index: number) => {
    setSteps(steps.filter((_, i) => i !== index));
  };

  const handleSave = async () => {
    if (!name.trim()) return alert('Journey name is required');
    setLoading(true);
    try {
      await createJourney({ name, steps });
      setName('');
      setSteps([{ action: 'goto', value: '' }]);
      await loadJourneys();
    } catch (e: any) {
      alert(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deleteJourney(id);
      await loadJourneys();
    } catch (e: any) {
      alert(e.message);
    }
  };

  return (
    <div className="flex h-full gap-4">
      <div className="w-1/2 p-6 overflow-auto">
        <h2 className="text-xl font-bold mb-4">Create Journey Template</h2>
        
        <div className="mb-4">
          <label className="block text-sm font-medium mb-1 text-gray-700">Journey Name</label>
          <input 
            className="border p-2 rounded w-full border-gray-300 shadow-sm"
            placeholder="e.g., Guest Checkout Flow"
            value={name}
            onChange={e => setName(e.target.value)}
          />
        </div>

        <div className="space-y-3 mb-4">
          {steps.map((step, idx) => (
            <div key={idx} className="flex gap-2 items-center bg-gray-50 p-3 rounded border">
              <span className="text-gray-400 font-mono text-sm w-6">{idx + 1}.</span>
              
              <select 
                className="border p-2 rounded border-gray-300"
                value={step.action}
                onChange={e => handleUpdateStep(idx, { action: e.target.value as any })}
              >
                <option value="goto">Navigate (Goto URL)</option>
                <option value="click">Click Element</option>
                <option value="fill">Fill Input</option>
                <option value="wait">Wait (Delay)</option>
              </select>

              {['click', 'fill'].includes(step.action) && (
                <input 
                  className="border p-2 rounded flex-1 border-gray-300"
                  placeholder="CSS Selector (e.g. #login-btn)"
                  value={step.selector || ''}
                  onChange={e => handleUpdateStep(idx, { selector: e.target.value })}
                />
              )}

              {['goto', 'fill', 'wait'].includes(step.action) && (
                <input 
                  className="border p-2 rounded flex-1 border-gray-300"
                  placeholder={step.action === 'wait' ? "Milliseconds (e.g. 2000)" : "Value / URL"}
                  value={step.value || ''}
                  onChange={e => handleUpdateStep(idx, { value: e.target.value })}
                />
              )}

              <button 
                onClick={() => handleRemoveStep(idx)}
                className="p-2 text-gray-400 hover:text-red-500 rounded hover:bg-gray-200"
              >
                <IconTrash />
              </button>
            </div>
          ))}
        </div>

        <div className="flex gap-2">
          <button 
            onClick={handleAddStep}
            className="px-4 py-2 bg-gray-100 hover:bg-gray-200 text-gray-800 rounded flex items-center gap-2"
          >
            <IconPlus /> Add Step
          </button>
          
          <button 
            onClick={handleSave}
            disabled={loading}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded flex items-center gap-2 ml-auto"
          >
            <IconSave /> Save Template
          </button>
        </div>
      </div>

      <div className="w-1/2 border-l border-gray-200 bg-gray-50 p-6 overflow-auto">
        <h3 className="text-lg font-bold mb-4">Saved Journeys</h3>
        {journeys.length === 0 ? (
          <p className="text-gray-500 text-sm">No custom journeys saved yet.</p>
        ) : (
          <div className="space-y-4">
            {journeys.map(j => (
              <div key={j.id} className="bg-white border p-4 rounded shadow-sm">
                <div className="flex justify-between items-start mb-2">
                  <h4 className="font-medium text-gray-900">{j.name}</h4>
                  <button 
                    onClick={() => handleDelete(j.id)}
                    className="text-gray-400 hover:text-red-600"
                  >
                    <IconTrash />
                  </button>
                </div>
                <div className="text-xs text-gray-500 mb-2">Created: {new Date(j.created_at).toLocaleString()}</div>
                <div className="space-y-1">
                  {j.steps.map((s, idx) => (
                    <div key={idx} className="text-sm flex gap-2">
                      <span className="text-gray-400 font-mono w-4">{idx+1}.</span>
                      <span className="font-semibold text-blue-700">{s.action.toUpperCase()}</span>
                      {s.selector && <span className="text-gray-600">[{s.selector}]</span>}
                      {s.value && <span className="text-gray-800 font-mono">"{s.value}"</span>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
