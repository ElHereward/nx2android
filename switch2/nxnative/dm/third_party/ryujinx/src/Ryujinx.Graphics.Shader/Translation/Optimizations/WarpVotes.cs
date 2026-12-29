using Ryujinx.Graphics.Shader.IntermediateRepresentation;
using System.Collections.Generic;

using static Ryujinx.Graphics.Shader.IntermediateRepresentation.OperandHelper;

namespace Ryujinx.Graphics.Shader.Translation.Optimizations
{
    // nxnative: votes on a host whose subgroups are wider than the 32 lanes of a warp. A vote is a ballot compared with 0, and the lane's own word of the ballot is a choice of four;
    // NVIDIA's compiler makes a warp-wide OR of a word out of 32 of them, one for each bit: vote.any(word & 1), vote.any(word & 2), ... put together again by selects and ORs. Fire Emblem
    // Fortune's Weave's light culling (35d12d6f98fa05e2) has 11 such words, 1,424 ballots, and took 15.5 of the frame's 33 ms on an Adreno 740. So the votes of a block on constant bits of
    // the same word share one reduction, a bitwise OR over the warp (ReduceOrWarp), and each is a test of its bits; the selects and ORs around them fold into a mask of that word.
    // The votes stay where they are and the reduction stands at the first, so the lanes it asks are theirs. A ballot whose value matters, or with no such partner, becomes the four
    static class WarpVotes
    {
        public static void RunPass(BasicBlock[] blocks)
        {
            HashSet<Operand> reduced = null;

            foreach (BasicBlock block in blocks)
            {
                Dictionary<Operand, List<LinkedListNode<INode>>> words = null;
                List<LinkedListNode<INode>> votes = null;

                for (LinkedListNode<INode> node = block.Operations.First; node != null; node = node.Next)
                {
                    if (node.Value is Operation { Inst: Instruction.BallotWarp } vote)
                    {
                        (votes ??= []).Add(node);

                        if (TryGetBits(vote, out Operand word, out _))
                        {
                            words ??= [];

                            if (!words.TryGetValue(word, out List<LinkedListNode<INode>> list))
                            {
                                words.Add(word, list = []);
                            }

                            list.Add(node);
                        }
                    }
                }

                if (votes == null)
                {
                    continue;
                }

                if (words != null)
                {
                    foreach ((Operand word, List<LinkedListNode<INode>> list) in words)
                    {
                        if (list.Count < 2)
                        {
                            continue;
                        }

                        Operand any = Local();

                        block.Operations.AddBefore(list[0], new Operation(Instruction.ReduceOrWarp, any, word));
                        (reduced ??= []).Add(any);

                        foreach (LinkedListNode<INode> node in list)
                        {
                            Operation vote = (Operation)node.Value;

                            TryGetBits(vote, out _, out int bits);

                            Replace(node, new Operation(Instruction.BitwiseAnd, vote.Dest, any, Const(bits)));
                            votes.Remove(node);
                        }
                    }
                }

                foreach (LinkedListNode<INode> node in votes)
                {
                    ExpandBallot(block, node);
                }
            }

            if (reduced != null)
            {
                foreach (BasicBlock block in blocks)
                {
                    foreach (INode node in block.Operations)
                    {
                        if (node is Operation operation)
                        {
                            FoldMask(operation, reduced);
                        }
                    }
                }
            }
        }

        // ballot((word & bits) != 0), of which only "no lane" or "some lane" is asked
        private static bool TryGetBits(Operation vote, out Operand word, out int bits)
        {
            word = null;
            bits = 0;

            foreach (INode use in vote.Dest.UseOps)
            {
                if (use is not Operation { Inst: Instruction.CompareNotEqual or Instruction.CompareEqual } test || test.GetSource(0) != vote.Dest || !IsConst(test.GetSource(1), 0))
                {
                    return false;
                }
            }

            if (vote.GetSource(0).AsgOp is not Operation { Inst: Instruction.CompareNotEqual } compare || !IsConst(compare.GetSource(1), 0))
            {
                return false;
            }

            return TryGetMask(compare.GetSource(0), out word, out bits);
        }

        private static bool TryGetMask(Operand operand, out Operand word, out int bits)
        {
            word = null;
            bits = 0;

            if (operand.AsgOp is not Operation { Inst: Instruction.BitwiseAnd } and)
            {
                return false;
            }

            int constant = and.GetSource(1).Type == OperandType.Constant ? 1 : and.GetSource(0).Type == OperandType.Constant ? 0 : -1;

            if (constant < 0 || and.GetSource(constant ^ 1).Type != OperandType.LocalVariable)
            {
                return false;
            }

            word = and.GetSource(constant ^ 1);
            bits = and.GetSource(constant).Value;

            return true;
        }

        // (any & bits) != 0 ? bits : 0 with one bit set → any & bits; (any & a) | (any & b) → any & (a | b)
        private static void FoldMask(Operation operation, HashSet<Operand> reduced)
        {
            if (operation.Inst == Instruction.ConditionalSelect)
            {
                if (IsConst(operation.GetSource(2), 0) &&
                    operation.GetSource(1).Type == OperandType.Constant &&
                    operation.GetSource(0).AsgOp is Operation { Inst: Instruction.CompareNotEqual } compare &&
                    IsConst(compare.GetSource(1), 0) &&
                    TryGetMask(compare.GetSource(0), out Operand word, out int bits) &&
                    reduced.Contains(word) &&
                    bits == operation.GetSource(1).Value &&
                    (bits & (bits - 1)) == 0)
                {
                    operation.TurnInto(Instruction.BitwiseAnd, word);
                    operation.AppendSources([Const(bits)]);
                }
            }
            else if (operation.Inst == Instruction.BitwiseOr)
            {
                if (TryGetMask(operation.GetSource(0), out Operand wordA, out int bitsA) &&
                    TryGetMask(operation.GetSource(1), out Operand wordB, out int bitsB) &&
                    wordA == wordB &&
                    reduced.Contains(wordA))
                {
                    operation.TurnInto(Instruction.BitwiseAnd, wordA);
                    operation.AppendSources([Const(bitsA | bitsB)]);
                }
            }
        }

        // The ballot's word that holds the lane's own warp
        private static void ExpandBallot(BasicBlock block, LinkedListNode<INode> node)
        {
            Operation vote = (Operation)node.Value;
            Operand pred = vote.GetSource(0);
            Operand element = Insert(block, node, Instruction.ShiftRightU32, vote.GetSource(1), Const(5));
            Operand mask = InsertBallot(block, node, pred, 0);
            int words = vote.Index / 32;

            for (int index = 1; index < words; index++)
            {
                Operand own = Insert(block, node, Instruction.CompareEqual, element, Const(index));
                Operand other = InsertBallot(block, node, pred, index);

                if (index == words - 1)
                {
                    Replace(node, new Operation(Instruction.ConditionalSelect, vote.Dest, own, other, mask));
                }
                else
                {
                    mask = Insert(block, node, Instruction.ConditionalSelect, own, other, mask);
                }
            }
        }

        private static bool IsConst(Operand operand, int value)
        {
            return operand.Type == OperandType.Constant && operand.Value == value;
        }

        private static Operand Insert(BasicBlock block, LinkedListNode<INode> node, Instruction inst, params Operand[] sources)
        {
            Operand dest = Local();

            block.Operations.AddBefore(node, new Operation(inst, dest, sources));

            return dest;
        }

        private static Operand InsertBallot(BasicBlock block, LinkedListNode<INode> node, Operand pred, int index)
        {
            Operand dest = Local();

            block.Operations.AddBefore(node, new Operation(Instruction.Ballot, index, dest, pred));

            return dest;
        }

        private static void Replace(LinkedListNode<INode> node, Operation operation)
        {
            Operation old = (Operation)node.Value;

            for (int index = 0; index < old.SourcesCount; index++)
            {
                old.SetSource(index, null);
            }

            node.Value = operation;
        }
    }
}
