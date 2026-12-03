import numpy as np
import hashlib, psutil, platform, os, time, subprocess, requests
import onnxruntime as ort
from tokenizers import Tokenizer
from huggingface_hub import hf_hub_download
from getpass import getpass

BASE_URL = 'https://thclptejiztffcfessuf.supabase.co/functions/v1'
ANON_KEY = 'sb_publishable_0eEjiBpcmH8LrhgTnFsMBA_of8sDtuu'
MODEL_REPO = 'Xenova/distilbert-base-uncased-finetuned-sst-2-english'
TRANSLATION_REPO = 'facebook/m2m100_418M'
session = tokenizer = translation_model = translation_tokenizer = None
LANGUAGES = set('en fr de it es pt pl uk cs nl ro bg el sv hu da fi no sk sl hr sr bs mk sq et lv lt be ca gl is ga cy'.split())

def analyze_sentiment(text):
    global session, tokenizer
    if not isinstance(text, str) or not text.strip() or len(text)>5000:
        raise ValueError('Invalid text')
    if session is None:
        print('Loading AI model...')
        tokenizer = Tokenizer.from_file(hf_hub_download(MODEL_REPO, 'tokenizer.json'))
        tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(hf_hub_download(MODEL_REPO, 'onnx/model_quantized.onnx'), sess_options=options, providers=['CPUExecutionProvider'])
    encoded = tokenizer.encode(text)
    logits = session.run(None, {'input_ids':np.array([encoded.ids],dtype=np.int64),'attention_mask':np.array([encoded.attention_mask],dtype=np.int64)})[0][0]
    p = np.exp(logits-np.max(logits)); p /= p.sum()
    i = int(np.argmax(p))
    return {'label':['NEGATIVE','POSITIVE'][i], 'confidence':round(float(p[i]),6), 'model':'distilbert-sst2'}

def translate(payload):
    global translation_model, translation_tokenizer, session, tokenizer
    text, source, target = payload['text'], payload['source'], payload['target']
    if not isinstance(text,str) or not text.strip() or len(text)>1000:
        raise ValueError('Invalid translation text')
    if not ((source=='ru' and target in LANGUAGES) or (target=='ru' and source in LANGUAGES)):
        raise ValueError('Unsupported language pair')
    import torch
    from transformers import M2M100ForConditionalGeneration, M2M100Tokenizer
    if translation_model is None:
        session = tokenizer = None
        torch.set_num_threads(2)
        print('Loading translation model...')
        translation_tokenizer = M2M100Tokenizer.from_pretrained(TRANSLATION_REPO)
        translation_model = M2M100ForConditionalGeneration.from_pretrained(TRANSLATION_REPO).eval()
    translation_tokenizer.src_lang = source
    inputs = translation_tokenizer(text, return_tensors='pt')
    if inputs['input_ids'].shape[1]>512:
        raise ValueError('Text exceeds token limit')
    with torch.inference_mode():
        output = translation_model.generate(**inputs, forced_bos_token_id=translation_tokenizer.get_lang_id(target), max_new_tokens=512, num_beams=2)
    return {'text':translation_tokenizer.batch_decode(output,skip_special_tokens=True)[0], 'source':source,'target':target,'model':'m2m100-418m'}

def main(worker_key=None, stop_event=None, log=None):
    """Run worker in desktop mode; support clean stop and event reporting."""
    import threading
    stop_event = stop_event or threading.Event()
    log = log or print
    if worker_key is None:
        worker_key = getpass('Enter your Worker key: ').strip()
    if not worker_key:
        raise ValueError('Worker key is required')
    log('MindGrid AI Worker V5')
    start = time.perf_counter()
    for _ in range(100000):
        if stop_event.is_set(): return
        hashlib.sha256(b'MindGrid AI').digest()
    cpu_score = round(100000/max(time.perf_counter()-start, 0.001))
    gpu='Unknown'; vram_gb=0
    try:
        gpu=subprocess.check_output(['powershell','-NoProfile','-Command','(Get-CimInstance Win32_VideoController).Name'],text=True,timeout=15).strip()
    except Exception: pass
    try:
        vram_gb=round(float(subprocess.check_output(['nvidia-smi','--query-gpu=memory.total','--format=csv,noheader,nounits'],text=True,timeout=10).strip().splitlines()[0])/1024,2)
    except Exception: pass
    headers={'apikey':ANON_KEY,'x-worker-key':worker_key}
    http=requests.Session()
    def post(endpoint,data):
        return http.post(BASE_URL+'/'+endpoint,headers=headers,json=data,timeout=30)
    try:
        if stop_event.is_set(): return
        r=post('worker-register-v2',{'device':platform.node(),'cpu':platform.processor(),
            'threads':os.cpu_count(),'cores':psutil.cpu_count(logical=False),
            'ram_gb':round(psutil.virtual_memory().total/1024**3,2),'os':platform.system(),
            'cpu_score':cpu_score,'gpu':gpu,'vram_gb':vram_gb})
        r.raise_for_status(); worker_id=r.json()['worker_id']
        log('Registration successful: '+str(worker_id))
        while not stop_event.is_set():
            try:
                r=post('worker-get-job-v2',{'worker_id':worker_id})
                if r.status_code==429:
                    log('Rate limited. Retrying...')
                    stop_event.wait(10); continue
                r.raise_for_status(); job=r.json().get('job')
                if job:
                    kind=job['task_type']; p=job['payload']; started=time.perf_counter()
                    log('Job received: '+str(job['id'])+' '+str(kind))
                    if kind=='sum': result=sum(p['numbers'])
                    elif kind=='matrix_multiply': result=np.matmul(np.array(p['a']),np.array(p['b'])).tolist()
                    elif kind=='ai_sentiment': result=analyze_sentiment(p['text'])
                    elif kind=='ai_translation': result=translate(p)
                    else: raise ValueError('Unsupported task type')
                    # A job already claimed should be submitted even if Stop was pressed.
                    r=post('worker-submit-result-v2',{'worker_id':worker_id,'job_id':job['id'],
                        'result':result,'execution_time_ms':(time.perf_counter()-started)*1000})
                    r.raise_for_status()
                    log('Result accepted. Reward points: '+str(r.json().get('reward_points',0)))
                else:
                    log('Online. Waiting for jobs...')
            except Exception as exc:
                log('Worker error: '+str(exc))
            stop_event.wait(10)
    finally:
        http.close()
        log('Worker stopped')

if __name__=='__main__':
    import sys
    if '--test-translation' in sys.argv:
        print(translate({'text':'Добрый день! Как ваши дела?','source':'ru','target':'fr'}))
    else:
        main()
