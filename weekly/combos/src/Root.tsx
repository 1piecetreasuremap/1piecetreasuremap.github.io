import React from 'react';
import {Composition} from 'remotion';
import {Duel as DuelYgo} from './DuelYgo';
import {Duel as DuelOp} from './DuelOp';
const Any: React.FC<any> = (p) => (p.game === 'op' ? <DuelOp {...p} /> : <DuelYgo {...p} />);
const m = ({props}: any) => ({durationInFrames: props.total, width: props.W, height: props.H});
export const Root: React.FC = () => <Composition id="Duel" component={Any} fps={30} width={1920} height={1080} durationInFrames={300} defaultProps={{} as any} calculateMetadata={m as any} />;
