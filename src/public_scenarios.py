"""Bounded, historical-only score, tactical and tournament scenarios.

All inputs come from verified regulation results. No provider access, xG
data, persisted forecasts, private model artifacts or numerical dependency.
"""
from bisect import bisect_left
from collections import Counter, defaultdict, deque
from itertools import groupby
import math
import random

from src.public_model_lab import model_probabilities
from src.ucl.public_prediction import FEATURES, metrics, replay

VERSION = "public-poisson-form-v1"
TRIALS = (250, 500, 1000)
INTENSITIES = (80, 90, 100, 110, 120)
MAX_GOALS = 16
KNOCKOUT_STAGES = ("round_of_16", "quarterfinal", "semifinal", "final", "champion")
MONITOR_MIN = 30


def bounded(value):
    return min(5.0, max(.15, value))


class Goals:
    """Rolling 12-match scoring/conceding averages shrunk to a running prior."""
    def __init__(self):
        self.form = defaultdict(lambda: deque(maxlen=12))
        self.n = self.total = self.venue_n = self.venue_home = self.venue_away = 0

    def update(self, row):
        h, a = row['home_goals'], row['away_goals']
        self.form[row['home']].append((h,a))
        self.form[row['away']].append((a,h))
        self.n += 1; self.total += h+a
        if not row['neutral']:
            self.venue_n += 1; self.venue_home += h; self.venue_away += a

    def rates(self, home, away, neutral=False):
        mean = (self.total+40*1.35)/(2*self.n+40)
        def rate(club, side):
            form = self.form.get(club, ())
            return (sum(m[side] for m in form)+8*mean)/(len(form)+8)
        # Home vs away scoring share, shrunk toward 50/50; neutral is symmetric.
        share = (self.venue_home+20)/(self.venue_home+self.venue_away+40)
        return (bounded(rate(home,0)*rate(away,1)/mean*(1 if neutral else 2*share)),
                bounded(rate(away,0)*rate(home,1)/mean*(1 if neutral else 2*(1-share))))


def poisson(rate, limit=MAX_GOALS):
    values = [math.exp(-rate)]
    for goal in range(1,limit+1):
        values.append(values[-1]*rate/goal)
    total = sum(values)
    return [v/total for v in values]


def outcome_probs(home, away, limit=MAX_GOALS):
    ph, pa = poisson(home,limit), poisson(away,limit)
    draw = sum(h*a for h,a in zip(ph,pa))
    win = sum(h*sum(pa[:i]) for i,h in enumerate(ph))
    loss = sum(a*sum(ph[:i]) for i,a in enumerate(pa))
    return [win,draw,loss]


def score_scenario(state, home, away, neutral=False, home_intensity=100, away_intensity=100):
    if home==away or home not in state.form or away not in state.form or type(neutral) is not bool or type(home_intensity) is not int or type(away_intensity) is not int or home_intensity not in INTENSITIES or away_intensity not in INTENSITIES:
        raise ValueError('Invalid archived matchup or intensity')
    base = state.rates(home,away,neutral)
    rates = (bounded(base[0]*home_intensity/100),bounded(base[1]*away_intensity/100))
    ph, pa = [poisson(r) for r in rates]
    ranked = sorted(((h,a,p*q) for h,p in enumerate(ph) for a,q in enumerate(pa)),key=lambda v:(-v[2],v[0],v[1]))
    return {'baseline_rates':list(base),'scenario_rates':list(rates),'baseline_probabilities':outcome_probs(*base),
            'probabilities':outcome_probs(*rates),'top_scorelines':[{'home_goals':h,'away_goals':a,'probability':p} for h,a,p in ranked[:8]],
            'other_score_probability':1-sum(v[2] for v in ranked[:8]),
            'both_score':(1-ph[0])*(1-pa[0]),'over_2_5':sum(p*q for h,p in enumerate(ph) for a,q in enumerate(pa) if h+a>=3),
            'goal_limit':MAX_GOALS,'model_version':VERSION,
            'scope':'Independent Poisson on archived goals; intensity scales the goal rate hypothetically, not a learned tactical effect or shot-based xG.'}


def prepare_goals(rows, test_seasons):
    """Chronological goal-model test; each day is predicted before any update."""
    state=Goals(); count=correct=0; loss=absolute=0.0
    for _,group in groupby(sorted(rows,key=lambda r:r['date']),key=lambda r:r['date']):
        day=list(group)
        for m in day:
            if m['season'] not in test_seasons:
                continue
            rates=state.rates(m['home'],m['away'],m['neutral'])
            p=outcome_probs(*rates)
            correct+=int(max(range(3),key=p.__getitem__)==2-m['result'])
            for actual,r in zip((m['home_goals'],m['away_goals']),rates):
                loss+=r-actual*math.log(r)+math.lgamma(actual+1)
                absolute+=abs(actual-r)
            count+=1
        for m in day: state.update(m)
    if not count: raise ValueError('No held-out goal evaluation')
    return state, {'matches':count,'seasons':list(test_seasons),'outcome_accuracy':correct/count,
                   'score_log_loss':loss/count,'mean_absolute_goals_error':absolute/(2*count)}


def tie_probability(state, a, b, final=False):
    """No away-goals rule. Extra time uses one-third of the second-leg/final rates."""
    first=state.rates(a,b,final)
    if final:
        aggregate=extra=first
    else:
        reverse=state.rates(b,a,False)[::-1]
        aggregate=tuple(x+y for x,y in zip(first,reverse));extra=reverse
    w,d,_=outcome_probs(*aggregate,limit=40)
    ew,ed,_=outcome_probs(*(r/3 for r in extra))
    return w+d*(ew+.5*ed)


def bracket(state, clubs, trials, seed):
    if len(clubs) not in (4,8,16) or len(set(clubs))!=len(clubs) or any(c not in state.form for c in clubs) or type(trials) is not int or trials not in TRIALS or type(seed) is not int or not 0<=seed<=2**32-1:
        raise ValueError('Invalid tournament scenario')
    probabilities={(a,b,final):tie_probability(state,a,b,final) for a in clubs for b in clubs if a!=b for final in (False,True)}
    counters={stage:Counter() for stage in KNOCKOUT_STAGES}; rng=random.Random(seed); sample=[]
    stage_by_size={16:'round_of_16',8:'quarterfinal',4:'semifinal',2:'final'}
    for t in range(trials):
        active=list(clubs)
        while len(active)>1:
            stage=stage_by_size[len(active)];counters[stage].update(active);winners=[]
            for a,b in zip(active[::2],active[1::2]):
                p=probabilities[a,b,len(active)==2]; winner=a if rng.random()<p else b
                winners.append(winner)
                if t==0: sample.append({'stage':stage,'a':a,'b':b,'winner':winner,'a_advance':p})
            active=winners
        counters['champion'].update(active)
    result=[{'club':c,**{stage:counters[stage][c]/trials for stage in KNOCKOUT_STAGES}} for c in clubs]
    result.sort(key=lambda r:(-r['champion'],r['club']))
    return {'clubs':list(clubs),'trials':trials,'seed':seed,'stages':list(KNOCKOUT_STAGES[5-(len(clubs).bit_length()):]),
            'results':result,'sample_bracket':sample,
            'scope':'Hypothetical UCL bracket: two-leg aggregate, neutral single final, Poisson extra time, 50/50 penalties. No away-goals rule, current squads or official draw.'}


def league_options(rows, validation_season):
    """Freeze preseason state and retain schedule identity, never actual season scores."""
    options={}
    for season in sorted({m['season'] for m in rows if m['stage']=='League stage' and m['season']>validation_season},reverse=True):
        current=[m for m in rows if m['season']==season and m['stage']=='League stage']
        clubs=sorted({m[k] for m in current for k in ('home','away')})
        h,a=Counter(m['home'] for m in current),Counter(m['away'] for m in current)
        if len(clubs)!=36 or len(current)!=144 or len({frozenset((m['home'],m['away'])) for m in current})!=144 or any(h[c]!=4 or a[c]!=4 for c in clubs):
            raise ValueError('Incomplete historical UCL league-stage schedule')
        previous=[m for m in rows if m['season']<season]; state=Goals()
        for m in sorted(previous,key=lambda r:r['date']): state.update(m)
        cutoff=max(m['date'] for m in previous)
        if cutoff>=min(m['date'] for m in current): raise ValueError('Invalid preseason cutoff')
        options[season]={'clubs':clubs,'fixtures':[(m['home'],m['away'],m['neutral']) for m in current],
                         'rating_cutoff':cutoff,'state':state}
    if not options: raise ValueError('No eligible league-stage schedules')
    return options


def cdf(prob):
    result=[];total=0.0
    for p in prob: total+=p; result.append(total)
    result[-1]=1.0
    return result


def league_simulation(option, trials, seed):
    if type(trials) is not int or trials not in TRIALS or type(seed) is not int or not 0<=seed<=2**32-1:
        raise ValueError('Invalid simulation budget')
    clubs=option['clubs']; indexes={c:i for i,c in enumerate(clubs)};n=len(clubs)
    games=[(indexes[h],indexes[a],*(cdf(poisson(r)) for r in option['state'].rates(h,a,neutral))) for h,a,neutral in option['fixtures']]
    rng=random.Random(seed);top=[0]*n;playoff=[0]*n;points=[0]*n;ranks=[0]*n
    for _ in range(trials):
        pts=[0]*n;gd=[0]*n;gf=[0]*n
        for h,a,hc,ac in games:
            hg=bisect_left(hc,rng.random());ag=bisect_left(ac,rng.random())
            pts[h]+=3*(hg>ag)+(hg==ag);pts[a]+=3*(ag>hg)+(hg==ag)
            gd[h]+=hg-ag;gd[a]+=ag-hg;gf[h]+=hg;gf[a]+=ag
        # Simplified table: random tie after the three published criteria.
        order=sorted(range(n),key=lambda i:(-pts[i],-gd[i],-gf[i],rng.random()))
        for rank,i in enumerate(order,1):
            top[i]+=rank<=8;playoff[i]+=9<=rank<=24;points[i]+=pts[i];ranks[i]+=rank
    results=[{'club':c,'top8':top[i]/trials,'playoff':playoff[i]/trials,'eliminated':(trials-top[i]-playoff[i])/trials,
              'mean_points':points[i]/trials,'mean_rank':ranks[i]/trials} for i,c in enumerate(clubs)]
    results.sort(key=lambda r:(r['mean_rank'],r['club']))
    return {'trials':trials,'seed':seed,'rating_cutoff':option['rating_cutoff'],'fixtures':len(games),'results':results,
            'scope':'Historical schedule only; preseason goal state. Points, goal difference, goals scored, then random residual ties; not official UEFA tie-breaks.'}


def monitoring(rows, lab):
    """Fixed training-reference histograms and per-season retrospective metrics."""
    examples,_=replay(rows); models=lab['models'];report=models['logistic']['report']
    training=[x for x in examples if x[0]<report['validation_season']]
    bins=[]
    def distribution(values, edges):
        counts=Counter(bisect_left(edges,v) for v in values)
        return [counts[i]/len(values) for i in range(len(edges)+1)]
    for j,name in enumerate(FEATURES[1:],1):
        values=sorted(x[j] for _,x,_ in training)
        edges=sorted({values[(len(values)-1)*q//4] for q in (1,2,3)})
        bins.append((j,name,edges,distribution(values,edges)))
    seasons=[]
    for season in report['test_seasons']:
        test=[item for item in examples if item[0]==season]
        sample=len(test)
        drift=[]
        for j,name,edges,reference in bins:
            observed=distribution([x[j] for _,x,_ in test],edges)
            drift.append({'feature':name,'total_variation':sum(abs(a-b) for a,b in zip(reference,observed))/2})
        seasons.append({'season':season,'matches':sample,'sample_sufficient':sample>=MONITOR_MIN,'feature_shift':drift,
                        'models':{key:metrics(test,lambda x:model_probabilities(model,x)) for key,model in models.items()}})
    return {'training_seasons':report['training_seasons'],'training_matches':len(training),'minimum_review_sample':MONITOR_MIN,
            'seasons':seasons,'scope':'Retrospective feature-bucket total variation (0–1) and dated historical test metrics; no live drift, alert threshold or prospective scoring.'}
