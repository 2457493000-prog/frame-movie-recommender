"""AI-generated: chronological predict-then-learn evaluation, never shown in app.

Historical user IDs here belong only to this isolated experiment. This script
does not read or mutate the app's users, ratings, baseline or live model.
"""
import argparse
import copy
import hashlib
import json
import numpy as np
import pandas as pd
from cinema.config import DATA
from cinema.recommender import predict, learn
from scripts.bootstrap import download, fit

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--epochs',type=int,default=10)
    args = parser.parse_args()
    directory = download()
    ratings = pd.read_csv(directory/'ratings.csv')
    links = pd.read_csv(directory/'links.csv').dropna(subset=['tmdbId'])
    links['tmdbId'] = links.tmdbId.astype(int)
    # Sort rating events by time before splitting. The model is trained on the earlier
    # events and evaluated on the later ones.
    frame = ratings.merge(links[['movieId','tmdbId']],on='movieId').sort_values(['timestamp','userId','movieId'],kind='stable')
    cutoff = int(len(frame)*.8)
    # Keep all equal timestamps on the same side of the boundary.
    timestamp = int(frame.iloc[cutoff].timestamp)
    train,test = frame[frame.timestamp<timestamp],frame[frame.timestamp>=timestamp]
    # Make two independent copies of the same starting parameters so changes to the
    # online model cannot affect the frozen comparison.
    frozen = fit(train,epochs=args.epochs,include_users=True)
    online = copy.deepcopy(frozen)
    errors = {'frozen':[],'online':[]}
    for row in test.itertuples():
        # Predict with both models before revealing this rating to the online model.
        # The frozen model never learns from the test period.
        for name,model in [('frozen',frozen),('online',online)]:
            errors[name].append(predict(model,int(row.userId),int(row.tmdbId))-row.rating)
        learn(online,int(row.userId),int(row.tmdbId),float(row.rating))
    # MAE measures the average absolute miss in stars. RMSE squares misses first,
    # giving larger errors more weight.
    metrics = {name:{'MAE':float(np.abs(err).mean()),'RMSE':float(np.sqrt(np.square(err).mean()))} for name,err in errors.items()}
    report = {'split':'global chronological 80/20; ties stay in test','protocol':'predict then learn; each test label used once after prediction',
        'train_ratings':len(train),'test_ratings':len(test),'cutoff_timestamp':timestamp,'epochs':args.epochs,'seed':42,
        'ratings_sha256':hashlib.sha256((directory/'ratings.csv').read_bytes()).hexdigest(),'metrics':metrics,
        'caveat':'Single temporal split on MovieLens; this does not establish causal improvement or performance on new TMDB films.'}
    # Save the metrics with their data fingerprint and training settings so another run
    # can be compared with this one.
    dest = DATA/'evaluation.json'
    dest.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    main()
